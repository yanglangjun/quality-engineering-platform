"""Docker-isolated executor for project workloads; requires a trusted Docker daemon."""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time
import uuid
from typing import Mapping
from types import MappingProxyType
from threading import Event

from .local_process import LocalProcessExecutor
from .models import ExecutionRequest, ExecutionResult, ExecutionStatus
from .resources import ExecutionResourceRegistry


def _docker_daemon_fingerprint(environment: Mapping[str, str]) -> str:
    home = environment.get("HOME") or os.environ.get("HOME")
    identity = {
        "path": environment.get("PATH") or os.environ.get("PATH", ""),
        "docker_config": environment.get("DOCKER_CONFIG") or (
            str(Path(home) / ".docker") if home else None
        ),
        "docker_context": environment.get("DOCKER_CONTEXT") or "default",
        "docker_host": environment.get("DOCKER_HOST"),
        "docker_tls_verify": environment.get("DOCKER_TLS_VERIFY"),
        "docker_cert_path": environment.get("DOCKER_CERT_PATH"),
    }
    payload = json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _docker_inspect_confirms_absent(kind: str, name: str, result: ExecutionResult) -> bool:
    """Return true only for an explicit Docker inspect response that names a missing resource.

    Docker daemon, socket, context, timeout, and CLI failures can themselves contain
    phrases such as "no such file" or "not found". Those are not evidence that the
    inspected container/network is absent, so only accept the complete resource-
    specific error lines emitted by Docker inspect.
    """
    if kind not in {"container", "network"} or result.status is not ExecutionStatus.FAILED:
        return False
    if result.exit_code is None or result.exit_code == 0:
        return False

    # Docker CLI emits an empty JSON array on stdout for a missing inspect target,
    # while the resource-specific daemon diagnostic is written to stderr.
    # Accept only that exact benign stdout payload; any other stdout means the
    # command produced additional/unexpected output and remains unverifiable.
    if result.stdout.strip() not in {"", "[]"}:
        return False
    diagnostic = result.stderr.strip()
    if not diagnostic:
        return False
    escaped_name = re.escape(name)
    if kind == "container":
        patterns = (
            rf"(?:Error: No such container:|Error response from daemon: No such container:)\s*{escaped_name}",
            rf"(?:Error: No such object:|Error response from daemon: No such object:)\s*{escaped_name}",
        )
    else:
        patterns = (
            rf"(?:Error: network|Error response from daemon: network)\s*{escaped_name}\s+not found",
        )
    return any(re.fullmatch(pattern, diagnostic, flags=re.IGNORECASE) for pattern in patterns)


def _default_container_user() -> str:
    uid = os.getuid() if hasattr(os, "getuid") else 10001
    gid = os.getgid() if hasattr(os, "getgid") else 10001
    if uid <= 0 or gid <= 0:
        return "10001:10001"
    return f"{uid}:{gid}"


@dataclass(frozen=True)
class DockerExecutionConfig:
    image: str
    workspace_root: str
    docker_executable: str = "docker"
    user: str = field(default_factory=_default_container_user)
    cpus: float = 1.0
    memory: str = "512m"
    pids_limit: int = 128
    tmpfs_size: str = "64m"
    cleanup_timeout_seconds: float = 10.0
    docker_environment: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.image, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/:@-]{0,254}", self.image):
            raise ValueError("image must be a valid, non-option Docker image reference")
        if not isinstance(self.workspace_root, str) or not self.workspace_root or "," in self.workspace_root:
            raise ValueError("workspace_root must be a non-empty path without Docker mount separators")
        if not isinstance(self.docker_executable, str) or not self.docker_executable:
            raise ValueError("docker_executable must be non-empty")
        if not isinstance(self.user, str) or not re.fullmatch(r"[1-9][0-9]*:[1-9][0-9]*", self.user):
            raise ValueError("user must be a numeric non-root UID:GID pair")
        if not isinstance(self.cpus, (int, float)) or isinstance(self.cpus, bool) or not math.isfinite(self.cpus) or self.cpus <= 0:
            raise ValueError("cpus must be finite and positive")
        if not isinstance(self.memory, str) or not re.fullmatch(r"[1-9][0-9]*(?:[bkmg])", self.memory.lower()):
            raise ValueError("memory must be a positive Docker memory quantity (b, k, m, or g)")
        if not isinstance(self.pids_limit, int) or isinstance(self.pids_limit, bool) or self.pids_limit <= 0:
            raise ValueError("pids_limit must be a positive integer")
        if not isinstance(self.tmpfs_size, str) or not re.fullmatch(r"[1-9][0-9]*(?:k|m|g)", self.tmpfs_size.lower()):
            raise ValueError("tmpfs_size must be a positive k/m/g quantity")
        if not isinstance(self.cleanup_timeout_seconds, (int, float)) or isinstance(self.cleanup_timeout_seconds, bool) or not math.isfinite(self.cleanup_timeout_seconds) or self.cleanup_timeout_seconds <= 0:
            raise ValueError("cleanup_timeout_seconds must be finite and positive")
        env = dict(self.docker_environment)
        allowed = {"PATH", "HOME", "DOCKER_CONFIG", "DOCKER_HOST", "DOCKER_CONTEXT",
                   "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"}
        if set(env) - allowed:
            raise ValueError("docker_environment contains variables outside the Docker CLI allowlist")
        if any(not isinstance(k, str) or not isinstance(v, str) or "\x00" in k or "\x00" in v for k, v in env.items()):
            raise ValueError("docker_environment keys and values must be NUL-free strings")
        object.__setattr__(self, "docker_environment", MappingProxyType(env))


class DockerExecutor:
    """Run a workload in a hardened, single-workspace Docker container.

    The Docker daemon remains a privileged host service. This class does not
    mount its socket into the workload and is not a defense against daemon compromise.
    """

    def __init__(self, config: DockerExecutionConfig, *,
                 process_executor: LocalProcessExecutor | None = None,
                 resource_registry: ExecutionResourceRegistry | None = None):
        self._config = config
        root = Path(config.workspace_root).resolve(strict=True)
        if not root.is_dir():
            raise NotADirectoryError(str(root))
        home = Path.home().resolve()
        if root == home or root in home.parents:
            raise ValueError("workspace_root must not be the host home directory or one of its ancestors")
        if "," in str(root):
            raise ValueError("resolved workspace_root cannot contain Docker mount separators")
        self._workspace_root = root
        self._resource_registry = resource_registry
        cli_env = dict(config.docker_environment)
        if "PATH" not in cli_env:
            cli_env["PATH"] = os.environ.get("PATH", "")
        if "HOME" not in cli_env and os.environ.get("HOME"):
            cli_env["HOME"] = os.environ["HOME"]
        if "DOCKER_CONTEXT" not in cli_env and "DOCKER_HOST" not in cli_env:
            cli_env["DOCKER_CONTEXT"] = "default"
        self._docker_daemon_fingerprint = _docker_daemon_fingerprint(cli_env)
        self._process = process_executor or LocalProcessExecutor(base_environment=cli_env)

    @staticmethod
    def _container_name(execution_id: str, run_id: str | None = None) -> str:
        if run_id is not None:
            digest = hashlib.sha256(f"{run_id}:{execution_id}".encode("utf-8")).hexdigest()[:24]
            return f"qe-{digest}"
        safe = re.sub(r"[^a-zA-Z0-9_.-]+", "-", execution_id).strip("-.")[:48] or "run"
        return f"qe-{safe}-{uuid.uuid4().hex[:12]}"

    @staticmethod
    def _network_name(execution_id: str, run_id: str | None = None) -> str:
        if run_id is not None:
            digest = hashlib.sha256(f"{run_id}:{execution_id}:network".encode("utf-8")).hexdigest()[:20]
            return f"qe-net-{digest}"
        return f"qe-net-{uuid.uuid4().hex[:20]}"

    def _workspace_location(self, working_directory: str) -> str:
        requested = Path(working_directory).resolve(strict=True)
        if not requested.is_dir():
            raise NotADirectoryError(str(requested))
        try:
            relative = requested.relative_to(self._workspace_root)
        except ValueError as exc:
            raise ValueError("working_directory must resolve beneath the configured workspace_root") from exc
        return "/workspace" if str(relative) == "." else "/workspace/" + relative.as_posix()

    def _run_argv(self, request: ExecutionRequest, container_name: str,
                  environment_file: str | None = None,
                  network_name: str | None = None) -> tuple[str, ...]:
        workdir = self._workspace_location(request.working_directory)
        c = self._config
        argv = [
            c.docker_executable, "run", "--pull=never", "--name", container_name,
        ]
        if request.run_id is not None:
            argv.extend([
                "--label", "com.quality-engineering-platform.managed=true",
                "--label", f"com.quality-engineering-platform.run-id={request.run_id}",
                "--label", f"com.quality-engineering-platform.execution-id={request.execution_id}",
            ])
        argv.extend([
            "--network", network_name or "none", "--user", c.user,
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
            "--read-only", "--cpus", str(c.cpus), "--memory", c.memory,
            "--pids-limit", str(c.pids_limit),
            "--tmpfs", f"/tmp:rw,noexec,nosuid,nodev,size={c.tmpfs_size}",
            "--mount", f"type=bind,src={self._workspace_root},dst=/workspace",
            "--workdir", workdir,
        ])
        if environment_file is not None:
            argv.extend(["--env-file", environment_file])
        argv.extend([c.image, *request.command])
        return tuple(argv)

    def _cleanup_container(self, container_name: str) -> ExecutionResult | None:
        from datetime import datetime, timezone
        deadline = time.monotonic() + self._config.cleanup_timeout_seconds
        quiet_since = None
        last_result = None
        saw_container = False
        while time.monotonic() < deadline:
            inspect = self._process.execute(ExecutionRequest(
                execution_id=f'{container_name}-inspect',
                command=(self._config.docker_executable, 'container', 'inspect', container_name),
                working_directory=str(self._workspace_root),
                timeout_seconds=min(2.0, max(0.1, deadline - time.monotonic())),
                environment=dict(self._config.docker_environment), output_limit_bytes=16_384,
            ))
            last_result = inspect
            if inspect.status is ExecutionStatus.SUCCEEDED:
                saw_container = True
                quiet_since = None
                last_result = self._process.execute(ExecutionRequest(
                    execution_id=f'{container_name}-rm',
                    command=(self._config.docker_executable, 'rm', '--force', container_name),
                    working_directory=str(self._workspace_root),
                    timeout_seconds=min(2.0, max(0.1, deadline - time.monotonic())),
                    environment=dict(self._config.docker_environment), output_limit_bytes=16_384,
                ))
                time.sleep(0.05)
                continue
            absent = _docker_inspect_confirms_absent("container", container_name, inspect)
            if not absent:
                if inspect.status is ExecutionStatus.TIMED_OUT:
                    return ExecutionResult(
                        execution_id=f'{container_name}-cleanup',
                        status=ExecutionStatus.ERROR,
                        started_at=inspect.started_at,
                        finished_at=inspect.finished_at,
                        duration_seconds=inspect.duration_seconds,
                        error_type='ContainerCleanupTimeout',
                        error_message='container absence could not be confirmed because Docker inspect timed out',
                        stdout=inspect.stdout,
                        stderr=inspect.stderr,
                        stdout_truncated=inspect.stdout_truncated,
                        stderr_truncated=inspect.stderr_truncated,
                    )
                return inspect
            if quiet_since is None:
                quiet_since = time.monotonic()
            quiet_required = 0.5 if saw_container else self._config.cleanup_timeout_seconds
            if time.monotonic() - quiet_since >= quiet_required:
                return None
            time.sleep(0.1)
        now = datetime.now(timezone.utc)
        return ExecutionResult(
            execution_id=f'{container_name}-cleanup', status=ExecutionStatus.ERROR,
            started_at=last_result.started_at if last_result else now,
            finished_at=last_result.finished_at if last_result else now,
            duration_seconds=last_result.duration_seconds if last_result else 0.0,
            error_type='ContainerCleanupTimeout', error_message='container absence was not confirmed before cleanup deadline',
            stderr=last_result.stderr if last_result else '', stdout=last_result.stdout if last_result else '',
        )
    def _network_control(self, request: ExecutionRequest, suffix: str,
                         command: tuple[str, ...], timeout: float = 10.0) -> ExecutionResult:
        return self._process.execute(ExecutionRequest(
            execution_id=f"{request.execution_id}-{suffix}",
            command=command, working_directory=str(self._workspace_root),
            timeout_seconds=timeout, environment=dict(self._config.docker_environment),
            project_id=request.project_id, revision=request.revision,
            output_limit_bytes=16_384,
        ))

    def _prepare_internal_network(self, request: ExecutionRequest,
                                  requested_network_name: str | None = None) -> tuple[str | None, tuple[tuple[str, str], ...], str | None]:
        if not request.network_targets:
            return None, (), None
        network_name = requested_network_name or self._network_name(request.execution_id, request.run_id)
        network_create_command = [
            self._config.docker_executable, "network", "create",
            "--driver", "bridge", "--internal", "--label",
            "com.quality-engineering-platform.managed=true",
        ]
        if request.run_id is not None:
            network_create_command.extend([
                "--label", f"com.quality-engineering-platform.run-id={request.run_id}",
                "--label", f"com.quality-engineering-platform.execution-id={request.execution_id}",
            ])
        network_create_command.append(network_name)
        created = self._network_control(
            request, "network-create", tuple(network_create_command),
        )
        if created.status is not ExecutionStatus.SUCCEEDED:
            return None, (), created.stderr.strip() or created.error_message or "failed to create isolated internal network"
        connected: list[tuple[str, str]] = []
        for alias, container_id in sorted(request.network_targets.items()):
            result = self._network_control(
                request, "network-connect",
                (self._config.docker_executable, "network", "connect",
                 "--alias", alias, network_name, container_id),
            )
            if result.status is not ExecutionStatus.SUCCEEDED:
                cleanup_error = self._cleanup_internal_network(request, network_name, tuple(connected))
                detail = result.stderr.strip() or result.error_message or f"failed to attach target {alias}"
                if cleanup_error:
                    detail = f"{detail}; network cleanup failed: {cleanup_error}"
                return (network_name if cleanup_error else None), tuple(connected), detail
            connected.append((alias, container_id))
        return network_name, tuple(connected), None

    def _cleanup_internal_network(self, request: ExecutionRequest, network_name: str,
                                  connected: tuple[tuple[str, str], ...]) -> str | None:
        errors = []
        for alias, container_id in reversed(connected):
            result = self._network_control(
                request, "network-disconnect",
                (self._config.docker_executable, "network", "disconnect",
                 "--force", network_name, container_id),
            )
            if result.status is not ExecutionStatus.SUCCEEDED:
                detail = result.stderr.strip() or result.error_message or result.status.value
                lowered = detail.lower()
                already_disconnected = (
                    "not connected" in lowered
                    or ("endpoint" in lowered and any(
                        phrase in lowered for phrase in ("not found", "does not exist", "no such")
                    ))
                )
                if not already_disconnected:
                    errors.append(detail)
        removed = self._network_control(
            request, "network-remove",
            (self._config.docker_executable, "network", "rm", network_name),
        )
        if removed.status is not ExecutionStatus.SUCCEEDED:
            errors.append(removed.stderr.strip() or removed.error_message or removed.status.value)
        return "; ".join(errors) if errors else None

    def execute(self, request: ExecutionRequest, *, cancel_event: Event | None = None) -> ExecutionResult:
        container_name = self._container_name(request.execution_id, request.run_id)
        network_name = (
            self._network_name(request.execution_id, request.run_id)
            if request.network_targets else None
        )
        resource_identity = {
            "container_name": container_name,
            "network_name": network_name,
            "docker_executable": self._config.docker_executable,
            "docker_environment_digest": self._docker_daemon_fingerprint,
            "workspace_root": str(self._workspace_root),
            "labels": {
                "com.quality-engineering-platform.managed": "true",
                "com.quality-engineering-platform.run-id": request.run_id,
                "com.quality-engineering-platform.execution-id": request.execution_id,
            } if request.run_id is not None else {},
        }
        if request.run_id is not None:
            if self._resource_registry is None:
                raise ValueError("run-scoped Docker execution requires a durable resource registry")
            self._resource_registry.append(
                run_id=request.run_id, execution_id=request.execution_id,
                executor_kind="docker", event_type="prepared", identity=resource_identity,
            )
        environment_file = None
        connected_targets: tuple[tuple[str, str], ...] = ()
        try:
            if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) for key in request.environment):
                raise ValueError("container environment keys must be valid shell-style identifiers")
            if any("\n" in value or "\r" in value for value in request.environment.values()):
                raise ValueError("container environment values cannot contain newlines")
            if request.environment:
                fd, environment_file = tempfile.mkstemp(prefix="qe-docker-env-")
                os.chmod(environment_file, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                    for key, value in sorted(request.environment.items()):
                        stream.write(f"{key}={value}\n")
            created_network, connected_targets, network_error = self._prepare_internal_network(
                request, requested_network_name=network_name
            )
            network_name = created_network or network_name
            resource_identity["network_name"] = network_name
            if network_error:
                raise RuntimeError(f"controlled network setup failed: {network_error}")
            if request.run_id is not None:
                self._resource_registry.append(
                    run_id=request.run_id, execution_id=request.execution_id,
                    executor_kind="docker", event_type="started", identity=resource_identity,
                )
            argv = self._run_argv(request, container_name, environment_file, network_name)
        except Exception as exc:
            if environment_file:
                try:
                    os.unlink(environment_file)
                except FileNotFoundError:
                    pass
            cleanup_retry_error = None
            cleanup_retry_succeeded = False
            if network_name is not None:
                cleanup_retry_error = self._cleanup_internal_network(
                    request, network_name, connected_targets,
                )
                cleanup_retry_succeeded = cleanup_retry_error is None
            resource_error = None
            if request.run_id is not None:
                try:
                    self._resource_registry.append(
                        run_id=request.run_id, execution_id=request.execution_id,
                        executor_kind="docker",
                        event_type=("absent" if network_name is None or cleanup_retry_succeeded else "unknown"),
                        identity=resource_identity,
                    )
                except Exception as registry_exc:
                    resource_error = registry_exc
            from datetime import datetime, timezone
            now = datetime.now(timezone.utc)
            detail = str(exc)
            if cleanup_retry_succeeded:
                detail += "; temporary network cleanup succeeded on retry"
            elif cleanup_retry_error:
                detail += f"; temporary network cleanup retry failed: {cleanup_retry_error}"
            if resource_error is not None:
                detail += f"; resource ledger update failed: {type(resource_error).__name__}"
            return ExecutionResult(
                execution_id=request.execution_id, status=ExecutionStatus.ERROR,
                started_at=now, finished_at=now, duration_seconds=0.0,
                error_type=("ResourceRegistryError" if resource_error is not None else type(exc).__name__), error_message=detail,
            )

        try:
            result = self._process.execute(
                ExecutionRequest(
                    execution_id=request.execution_id, command=argv,
                    working_directory=str(self._workspace_root),
                    timeout_seconds=request.timeout_seconds,
                    environment=dict(self._config.docker_environment), project_id=request.project_id,
                    revision=request.revision, output_limit_bytes=request.output_limit_bytes,
                ),
                cancel_event=cancel_event,
            )
        except Exception as exc:
            from datetime import datetime, timezone
            now = datetime.now(timezone.utc)
            result = ExecutionResult(
                execution_id=request.execution_id, status=ExecutionStatus.ERROR,
                started_at=now, finished_at=now, duration_seconds=0.0,
                error_type=type(exc).__name__, error_message=str(exc),
            )
        finally:
            if environment_file:
                try:
                    os.unlink(environment_file)
                except FileNotFoundError:
                    pass

        if result.status is ExecutionStatus.FAILED and result.exit_code in {125, 126, 127}:
            result = ExecutionResult(
                execution_id=result.execution_id, status=ExecutionStatus.ERROR,
                started_at=result.started_at, finished_at=result.finished_at,
                duration_seconds=result.duration_seconds, stdout=result.stdout,
                stderr=result.stderr, stdout_truncated=result.stdout_truncated,
                stderr_truncated=result.stderr_truncated,
                error_type="DockerExecutionError",
                error_message=result.stderr.strip() or f"Docker CLI exited with status {result.exit_code}",
            )

        cleanup = self._cleanup_container(container_name)
        network_cleanup_error = None
        if network_name is not None:
            network_cleanup_error = self._cleanup_internal_network(request, network_name, connected_targets)
        resource_error = None
        if request.run_id is not None:
            try:
                self._resource_registry.append(
                    run_id=request.run_id, execution_id=request.execution_id,
                    executor_kind="docker",
                    event_type=("absent" if cleanup is None and network_cleanup_error is None else "unknown"),
                    identity=resource_identity,
                )
            except Exception as exc:
                resource_error = exc
        if resource_error is not None:
            return ExecutionResult(
                execution_id=result.execution_id, status=ExecutionStatus.ERROR,
                started_at=result.started_at, finished_at=result.finished_at,
                duration_seconds=result.duration_seconds, stdout=result.stdout,
                stderr=result.stderr, stdout_truncated=result.stdout_truncated,
                stderr_truncated=result.stderr_truncated,
                error_type="ResourceRegistryError",
                error_message=f"executor resource lifecycle could not be persisted: {type(resource_error).__name__}",
            )
        if network_cleanup_error and cleanup is None:
            cleanup = ExecutionResult(
                execution_id=f"{request.execution_id}-network-cleanup",
                status=ExecutionStatus.ERROR,
                started_at=result.started_at, finished_at=result.finished_at,
                duration_seconds=0.0, error_type="NetworkCleanupError",
                error_message=network_cleanup_error,
            )
        if cleanup is not None:
            detail = cleanup.error_message or cleanup.stderr or cleanup.stdout or cleanup.status.value
            if network_cleanup_error and network_cleanup_error not in detail:
                detail = f"{detail}; network cleanup failed: {network_cleanup_error}"
            if result.status is ExecutionStatus.SUCCEEDED:
                return ExecutionResult(
                    execution_id=result.execution_id, status=ExecutionStatus.ERROR,
                    started_at=result.started_at, finished_at=max(result.finished_at, cleanup.finished_at),
                    duration_seconds=result.duration_seconds + cleanup.duration_seconds,
                    stdout=result.stdout, stderr=result.stderr,
                    stdout_truncated=result.stdout_truncated, stderr_truncated=result.stderr_truncated,
                    error_type='ContainerCleanupError', error_message=f'Container cleanup could not be confirmed: {detail}',
                )
            return ExecutionResult(
                execution_id=result.execution_id, status=result.status,
                started_at=result.started_at, finished_at=max(result.finished_at, cleanup.finished_at),
                duration_seconds=result.duration_seconds + cleanup.duration_seconds,
                exit_code=result.exit_code, stdout=result.stdout, stderr=result.stderr,
                stdout_truncated=result.stdout_truncated, stderr_truncated=result.stderr_truncated,
                error_type='ContainerCleanupError', error_message=f'Container cleanup could not be confirmed: {detail}',
            )
        return result



class DockerExecutorRecoveryAdapter:
    """Read-only Docker resource absence verifier backed by the ownership ledger."""

    def __init__(self, config: DockerExecutionConfig, registry: ExecutionResourceRegistry,
                 *, process_executor: LocalProcessExecutor | None = None,
                 inspect_timeout_seconds: float = 2.0):
        if not isinstance(inspect_timeout_seconds, (int, float)) or isinstance(inspect_timeout_seconds, bool) or inspect_timeout_seconds <= 0:
            raise ValueError("inspect_timeout_seconds must be positive")
        self._config = config
        self._registry = registry
        self._timeout = float(inspect_timeout_seconds)
        cli_env = dict(config.docker_environment)
        if "PATH" not in cli_env:
            cli_env["PATH"] = os.environ.get("PATH", "")
        if "HOME" not in cli_env and os.environ.get("HOME"):
            cli_env["HOME"] = os.environ["HOME"]
        if "DOCKER_CONTEXT" not in cli_env and "DOCKER_HOST" not in cli_env:
            cli_env["DOCKER_CONTEXT"] = "default"
        self._docker_daemon_fingerprint = _docker_daemon_fingerprint(cli_env)
        self._process = process_executor or LocalProcessExecutor(base_environment=cli_env)

    def _resource_is_absent(self, kind: str, name: str) -> bool:
        result = self._process.execute(ExecutionRequest(
            execution_id=f"recovery-{uuid.uuid4().hex[:16]}",
            command=(self._config.docker_executable, kind, "inspect", name),
            working_directory=str(self._workspace_root),
            timeout_seconds=self._timeout,
            environment=dict(self._config.docker_environment),
            output_limit_bytes=16_384,
        ))
        if result.status is ExecutionStatus.SUCCEEDED:
            return False
        return _docker_inspect_confirms_absent(kind, name, result)

    @property
    def _workspace_root(self) -> Path:
        return Path(self._config.workspace_root).resolve(strict=True)

    def _all_resources_absent(self, latest: tuple[dict, ...], run_id: str) -> bool:
        for record in latest:
            if record["executor_kind"] != "docker":
                return False
            identity = record["identity"]
            labels = identity.get("labels")
            if (identity.get("docker_executable") != self._config.docker_executable
                    or identity.get("docker_environment_digest") != self._docker_daemon_fingerprint
                    or identity.get("workspace_root") != str(self._workspace_root)
                    or not isinstance(labels, dict)
                    or labels.get("com.quality-engineering-platform.managed") != "true"
                    or labels.get("com.quality-engineering-platform.run-id") != run_id
                    or labels.get("com.quality-engineering-platform.execution-id") != record["execution_id"]):
                return False
            container_name = identity.get("container_name")
            if not isinstance(container_name, str) or not self._resource_is_absent("container", container_name):
                return False
            network_name = identity.get("network_name")
            if network_name is not None and (
                not isinstance(network_name, str)
                or not self._resource_is_absent("network", network_name)
            ):
                return False
        return True

    def verify_absent(self, *, run_id: str, snapshot: dict) -> bool:
        if not isinstance(snapshot, dict) or snapshot.get("run_id") != run_id:
            return False
        latest = self._registry.latest_for_run(run_id)
        if not latest:
            return False
        # After a crash or unknown state, require a quiet window to catch delayed
        # Docker daemon resource creation. A recorded cleanup still gets a fresh inspect.
        quiet_required = 0.0 if all(record["event_type"] == "absent" for record in latest) else self._config.cleanup_timeout_seconds
        deadline = time.monotonic() + quiet_required
        while True:
            if not self._all_resources_absent(latest, run_id):
                return False
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return True
            time.sleep(min(0.25, remaining))

"""Platform-owned dispatch for the fixed P5.3.2 HTTP runner.

This service never executes commands supplied by TestCase assets. It creates the
runner argv, manifest/report locations, and environment on the platform side.
A successful process remains a running VerificationRun until the JUnit parser
(P5.3.3) reconciles case outcomes and closes the run.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import uuid
from threading import Event
from typing import Callable, Mapping

from api_discovery.execution.executor import Executor
from api_discovery.execution.models import ExecutionRequest, ExecutionResult, ExecutionStatus
from api_discovery.test_assets.repository import JsonTestAssetRepository
from .http_workload import HttpWorkloadBuilder, HttpWorkloadPolicy, render_manifest
from .models import ArtifactRecord, ExecutionRecord, VerificationRun
from .repository import JsonVerificationRepository


def _canonical_fingerprint_value(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _canonical_fingerprint_value(item) for key, item in sorted(value.items())}
    if isinstance(value, (tuple, list)):
        return [_canonical_fingerprint_value(item) for item in value]
    return value


def _case_fingerprint(case) -> str:
    raw = json.dumps(
        _canonical_fingerprint_value(asdict(case)),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True, slots=True)
class DispatchResult:
    run: VerificationRun
    execution: ExecutionRecord
    artifacts: tuple[ArtifactRecord, ...]


class VerificationDispatchService:
    """Dispatch approved HTTP cases through an injected P5 Executor.

    `workspace_root` must be the host path mounted as /workspace by DockerExecutor.
    The injected DockerExecutor owns the platform-configured image. No host
    execution fallback is attempted when the injected executor fails.
    """

    def __init__(
        self,
        *,
        executor: Executor,
        executor_kind: str,
        test_assets: JsonTestAssetRepository,
        verification_records: JsonVerificationRepository,
        workspace_root: Path | str,
        artifact_root: Path | str,
        builder: HttpWorkloadBuilder | None = None,
        secret_resolver: Callable[[str], str] | None = None,
        timeout_seconds: float = 300.0,
        output_limit_bytes: int = 1_048_576,
        network_targets: Mapping[str, str] | None = None,
    ) -> None:
        if not executor_kind or not executor_kind.strip():
            raise ValueError("executor_kind must not be empty")
        if not isinstance(timeout_seconds, (int, float)) or isinstance(timeout_seconds, bool) or not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if not isinstance(output_limit_bytes, int) or isinstance(output_limit_bytes, bool) or output_limit_bytes < 0:
            raise ValueError("output_limit_bytes must be non-negative")
        self._executor = executor
        self._executor_kind = executor_kind
        self._assets = test_assets
        self._records = verification_records
        self._workspace = Path(workspace_root).resolve(strict=True)
        if not self._workspace.is_dir():
            raise NotADirectoryError(str(self._workspace))
        self._artifact_root = Path(artifact_root).resolve()
        self._artifact_root.mkdir(parents=True, exist_ok=True)
        self._builder = builder or HttpWorkloadBuilder()
        self._secret_resolver = secret_resolver
        self._timeout = float(timeout_seconds)
        self._output_limit = output_limit_bytes
        self._network_targets = dict(network_targets or {})
        hostname_pattern = re.compile(
            r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)(?:\.(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?))*"
        )
        for alias, container_id in self._network_targets.items():
            if not isinstance(alias, str) or not hostname_pattern.fullmatch(alias):
                raise ValueError("network target aliases must be valid lowercase DNS hostnames")
            if not isinstance(container_id, str) or not re.fullmatch(r"[0-9a-f]{64}", container_id):
                raise ValueError("network target containers must use immutable 64-character Docker IDs")
        if executor_kind.lower() == "docker" and not self._network_targets:
            # Docker remains no-network unless the platform deployment explicitly
            # binds approved service host aliases to immutable container IDs.
            self._docker_requires_network_targets = True
        else:
            self._docker_requires_network_targets = False

    @staticmethod
    def _redact(value: str, secrets) -> str:
        for secret in secrets:
            if secret:
                value = value.replace(secret, "[REDACTED]")
        return value

    def _workspace_run_dir(self, run_id: str) -> Path:
        """Create a run directory without following pre-existing symlinks."""
        current = self._workspace
        for part in (".workspace", "verification-workloads", run_id):
            current = current / part
            if current.is_symlink():
                raise ValueError("workspace workload path must not contain symlinks")
            current.mkdir(exist_ok=True)
            if current.is_symlink() or not current.is_dir():
                raise ValueError("workspace workload path is not a safe directory")
            resolved = current.resolve(strict=True)
            if self._workspace not in resolved.parents:
                raise ValueError("workspace workload path escapes configured workspace")
        return current

    def _workspace_report_path(self, run_id: str) -> Path:
        directory = self._workspace_run_dir(run_id)
        report = directory / "junit.xml"
        if report.is_symlink():
            raise ValueError("workspace report path must not be a symlink")
        resolved = report.resolve(strict=False)
        if resolved.parent != directory.resolve(strict=True):
            raise ValueError("workspace report path escapes run directory")
        return report

    def _prepare_runner(self, run_directory: Path) -> Path:
        """Copy the platform-owned fixed runner into the mounted run workspace."""
        source = Path(__file__).with_name("http_runner.py")
        runner = run_directory / "http_runner.py"
        if os.path.lexists(runner):
            raise ValueError("workspace runner path already exists or is a symlink")
        runner_bytes = source.read_bytes()
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(runner, flags, 0o600)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(runner_bytes)
                stream.flush()
                os.fsync(stream.fileno())
        except Exception:
            try:
                runner.unlink()
            except FileNotFoundError:
                pass
            raise
        return runner

    @staticmethod
    def _secret_names(manifest: Mapping) -> tuple[str, ...]:
        names: set[str] = set()
        for case in manifest["cases"]:
            for step in case["steps"]:
                for value in step["headers"].values():
                    if isinstance(value, dict) and set(value) == {"secret_env"}:
                        names.add(value["secret_env"])
        return tuple(sorted(names))

    @staticmethod
    def _artifact_id(run_id: str, kind: str) -> str:
        return f"artifact-{hashlib.sha256(run_id.encode()).hexdigest()[:32]}-{kind}"

    def _write_artifact(self, run_id: str, kind: str, filename: str,
                        data: bytes, media_type: str, execution_id: str | None = None) -> ArtifactRecord:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", filename):
            raise ValueError("unsafe artifact filename")
        directory = self._artifact_root / run_id
        directory.mkdir(parents=True, exist_ok=True)
        root = self._artifact_root.resolve()
        target = (directory / filename).resolve()
        if target.parent != directory.resolve() or root not in target.parents:
            raise ValueError("artifact path escapes configured artifact root")
        temporary = target.with_name("." + target.name + "." + uuid.uuid4().hex + ".tmp")
        try:
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
        finally:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass
        artifact = ArtifactRecord(
            artifact_id=self._artifact_id(run_id, kind), run_id=run_id,
            execution_id=execution_id, kind=kind,
            relative_path=f"{run_id}/{filename}", media_type=media_type,
            size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
        )
        self._records.save_artifact(artifact)
        return artifact

    def dispatch(
        self, *, run_id: str, project_id: str, revision: str,
        case_ids: tuple[str, ...], policy: HttpWorkloadPolicy,
        cancel_event: Event | None = None,
        plan_id: str | None = None, diff_id: str | None = None,
        attempt_number: int | None = None, triggered_by: str | None = None,
        expected_case_fingerprints: Mapping[str, Mapping[str, str]] | None = None,
    ) -> DispatchResult:
        if (not isinstance(run_id, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,117}", run_id)
                or run_id in {".", ".."}):
            raise ValueError("run_id must be a safe 1-118 character identifier")
        if not case_ids or len(case_ids) != len(set(case_ids)):
            raise ValueError("case_ids must be a non-empty unique sequence")
        # Reject incomplete plan linkage before loading assets or creating any
        # workspace directories/files, so invalid requests leave no workload residue.
        linkage_values = (plan_id, diff_id, attempt_number, triggered_by)
        if any(value is not None for value in linkage_values) and not all(
            value is not None for value in linkage_values
        ):
            raise ValueError(
                "plan_id, diff_id, attempt_number, and triggered_by must be provided together"
            )
        linkage = {
            "plan_id": plan_id, "diff_id": diff_id,
            "attempt_number": attempt_number, "triggered_by": triggered_by,
        }
        # Validate the complete run model before loading assets or creating any
        # workspace files. This also validates every optional plan-linkage value.
        now = datetime.now(timezone.utc)
        run = VerificationRun(
            run_id=run_id, project_id=project_id, revision=revision,
            case_ids=tuple(case_ids), status="queued", created_at=now, **linkage,
        )
        if expected_case_fingerprints is not None and set(expected_case_fingerprints) != set(case_ids):
            raise ValueError("expected case fingerprints must exactly match the selected case IDs")
        cases = tuple(self._assets.load_case(case_id) for case_id in case_ids)
        if expected_case_fingerprints is not None:
            for case in cases:
                expected = expected_case_fingerprints.get(case.case_id)
                if (case.status != "approved" or not isinstance(expected, Mapping)
                        or expected.get("updated_at") != case.updated_at.isoformat()
                        or expected.get("sha256") != _case_fingerprint(case)):
                    raise ValueError(
                        "planned test case is no longer approved or its fingerprint changed: "
                        + case.case_id
                    )
        manifest = self._builder.build(
            run_id=run_id, project_id=project_id, revision=revision,
            cases=cases, policy=policy,
        )
        secret_names = self._secret_names(manifest)
        resolved_secrets: dict[str, str] = {}
        if secret_names and self._secret_resolver is None:
            raise ValueError("the workload references secrets but no secret resolver is configured")
        for name in secret_names:
            value = self._secret_resolver(name)  # type: ignore[misc]
            if not isinstance(value, str) or "\n" in value or "\r" in value or "\x00" in value:
                raise ValueError(f"secret resolver returned an invalid value for {name}")
            resolved_secrets[name] = value

        if self._docker_requires_network_targets:
            raise ValueError("Docker HTTP dispatch requires platform-configured controlled network targets")
        if self._network_targets and not set(policy.allowed_hosts).issubset(self._network_targets):
            raise ValueError("every allowed HTTP host must map to an explicitly configured network target")

        manifest_bytes = render_manifest(manifest).encode("utf-8")
        run_directory = self._workspace_run_dir(run_id)
        manifest_path = run_directory / "manifest.json"
        if manifest_path.is_symlink() or os.path.lexists(manifest_path):
            raise ValueError("workspace manifest path already exists or is a symlink")

        # Pytest opens --junitxml itself. Validate the destination before any
        # run record is persisted or executor is invoked; reject every existing
        # filesystem entry (including dangling symlinks, FIFOs and devices).
        report_path = run_directory / "junit.xml"
        if os.path.lexists(report_path):
            raise ValueError("workspace report path already exists or is a symlink")
        resolved_report_parent = report_path.parent.resolve(strict=True)
        if resolved_report_parent != run_directory.resolve(strict=True):
            raise ValueError("workspace report path escapes run directory")

        # DockerExecutor mounts only workspace_root at /workspace. Stage the
        # trusted platform runner inside this run directory instead of relying
        # on a repository path that is not present in the isolated container.
        runner_path = self._prepare_runner(run_directory)

        self._records.save_run(run)
        started = max(datetime.now(timezone.utc), now + timedelta(microseconds=1))
        running = VerificationRun(
            run_id=run_id, project_id=project_id, revision=revision,
            case_ids=tuple(case_ids), status="running", created_at=now,
            started_at=started, execution_id=f"{run_id}-execution", updated_at=started,
            **linkage,
        )
        self._records.save_run(running, expected_updated_at=run.updated_at)

        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(manifest_path, flags, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(manifest_bytes)
            stream.flush()
            os.fsync(stream.fileno())
        # The artifact copy is retained for audit; the workspace copy is the runner input.

        environment = {
            "QE_MANIFEST_PATH": f"/workspace/.workspace/verification-workloads/{run_id}/manifest.json",
            "QE_JUNIT_PATH": f"/workspace/.workspace/verification-workloads/{run_id}/junit.xml",
        }
        environment.update(resolved_secrets)

        execution_id = f"{run_id}-execution"
        command = (
            "python", "-m", "pytest",
            f"/workspace/.workspace/verification-workloads/{run_id}/{runner_path.name}",
            "-q", "--junitxml=/workspace/.workspace/verification-workloads/" + run_id + "/junit.xml",
        )
        request = ExecutionRequest(
            execution_id=execution_id, command=command,
            working_directory=str(self._workspace),
            timeout_seconds=self._timeout, environment=environment,
            project_id=project_id, revision=revision,
            output_limit_bytes=self._output_limit,
            network_targets=self._network_targets,
            run_id=run_id,
        )
        try:
            result = self._executor.execute(request, cancel_event=cancel_event)
        except Exception as exc:
            failed_at = max(datetime.now(timezone.utc), started + timedelta(microseconds=1))
            result = ExecutionResult(
                execution_id=execution_id, status=ExecutionStatus.ERROR,
                started_at=started, finished_at=failed_at,
                duration_seconds=max(0.0, (failed_at - started).total_seconds()),
                error_type=type(exc).__name__,
                error_message=str(exc),
            )
        finished = datetime.now(timezone.utc)
        redacted_stdout = result.stdout
        redacted_stderr = result.stderr
        for name in secret_names:
            secret = environment[name]
            if secret:
                redacted_stdout = redacted_stdout.replace(secret, "[REDACTED]")
                redacted_stderr = redacted_stderr.replace(secret, "[REDACTED]")
        # The report destination was checked before execution. Re-check
        # after execution before opening it, while O_NOFOLLOW/fstat below
        # protect the read itself.
        if report_path.is_symlink():
            raise ValueError("workspace report path must not be a symlink")
        report_bytes = None
        if report_path.exists():
            if report_path.is_symlink():
                raise ValueError("workspace report path must not be a symlink")
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            report_fd = os.open(report_path, flags)
            try:
                metadata = os.fstat(report_fd)
                if not stat.S_ISREG(metadata.st_mode):
                    raise ValueError("workspace report must be a regular file")
                if metadata.st_size <= 16 * 1024 * 1024:
                    with os.fdopen(report_fd, "rb", closefd=False) as stream:
                        candidate = stream.read(16 * 1024 * 1024 + 1)
                    if len(candidate) <= 16 * 1024 * 1024:
                        report_bytes = candidate
                        for secret in resolved_secrets.values():
                            if secret:
                                report_bytes = report_bytes.replace(secret.encode("utf-8"), b"[REDACTED]")
            finally:
                os.close(report_fd)
        artifact_kinds = ["manifest", "stdout", "stderr"]
        if report_bytes is not None:
            artifact_kinds.append("junit")
        record = ExecutionRecord(
            execution_id=execution_id, run_id=run_id, executor_kind=self._executor_kind,
            command=command, process_status=result.status, started_at=result.started_at,
            finished_at=result.finished_at, duration_seconds=result.duration_seconds,
            exit_code=result.exit_code, stdout=redacted_stdout, stderr=redacted_stderr,
            stdout_truncated=result.stdout_truncated, stderr_truncated=result.stderr_truncated,
            error_type=result.error_type,
            error_message=(result.error_message or "") if not resolved_secrets else self._redact(
                result.error_message or "", resolved_secrets.values()
            ),
            artifact_ids=tuple(self._artifact_id(run_id, kind) for kind in artifact_kinds),
        )
        self._records.save_execution(record)
        artifacts = [
            self._write_artifact(run_id, "manifest", "manifest.json", manifest_bytes, "application/json", execution_id),
            self._write_artifact(run_id, "stdout", "stdout.txt", redacted_stdout.encode(), "text/plain", execution_id),
            self._write_artifact(run_id, "stderr", "stderr.txt", redacted_stderr.encode(), "text/plain", execution_id),
        ]
        if report_bytes is not None:
            artifacts.append(self._write_artifact(
                run_id, "junit", "junit.xml", report_bytes,
                "application/xml", execution_id,
            ))
        # Every process outcome remains in the reconciliation path. In
        # particular, pytest commonly exits non-zero for assertion failures,
        # and timeout/cancellation may still leave a partial JUnit report.
        # Closing the run here would prevent P5.3.3 from persisting those
        # outcomes (or explicit unknown results when the report is absent).
        # The process status is already immutable in ExecutionRecord; the
        # reconciliation service alone owns the terminal run transition.
        return DispatchResult(running, record, tuple(artifacts))

from datetime import datetime, timezone
from pathlib import Path

import pytest

from api_discovery.execution.docker import _docker_daemon_fingerprint

from api_discovery.execution import (
    DockerExecutionConfig, DockerExecutor, ExecutionRequest,
    ExecutionResult, ExecutionStatus, ExecutionResourceRegistry,
    DockerExecutorRecoveryAdapter,
)


def _result(
    execution_id, status=ExecutionStatus.SUCCEEDED, *, exit_code=0,
    stderr="", stdout="", error_type=None,
):
    now = datetime.now(timezone.utc)
    if status in (ExecutionStatus.TIMED_OUT, ExecutionStatus.CANCELLED, ExecutionStatus.ERROR):
        exit_code = None
    return ExecutionResult(
        execution_id=execution_id, status=status, started_at=now,
        finished_at=now, duration_seconds=0.01, exit_code=exit_code,
        stderr=stderr, stdout=stdout, error_type=error_type,
    )


@pytest.mark.parametrize(
    ("kind", "diagnostic"),
    [
        ("container", "Error: No such container: qe-missing"),
        ("container", "Error: No such object: qe-missing"),
        ("network", "Error: network qe-missing not found"),
        ("container", "Error response from daemon: No such container: qe-missing"),
        ("network", "Error response from daemon: network qe-missing not found"),
    ],
)
def test_docker_inspect_absence_requires_exact_resource_error(kind, diagnostic):
    from api_discovery.execution.docker import _docker_inspect_confirms_absent

    result = _result("inspect", ExecutionStatus.FAILED, exit_code=1, stderr=diagnostic)
    assert _docker_inspect_confirms_absent(kind, "qe-missing", result)


@pytest.mark.parametrize(
    "diagnostic",
    [
        "Cannot connect to the Docker daemon at unix:///var/run/docker.sock: "
        "dial unix /var/run/docker.sock: connect: no such file or directory",
        'context "missing-context" not found: open /tmp/docker/context: no such file or directory',
        "Error response from daemon: network qe-other not found",
        "Error: No such container: qe-other",
        "Error: No such container: qe-missing\nadditional diagnostic output",
    ],
)
def test_docker_inspect_does_not_treat_daemon_or_other_resource_errors_as_absence(diagnostic):
    from api_discovery.execution.docker import _docker_inspect_confirms_absent

    result = _result("inspect", ExecutionStatus.FAILED, exit_code=1, stderr=diagnostic)
    assert not _docker_inspect_confirms_absent("container", "qe-missing", result)
    assert not _docker_inspect_confirms_absent("network", "qe-missing", result)


@pytest.mark.parametrize(
    ("kind", "diagnostic"),
    [
        ("container", "Error response from daemon: No such container: qe-missing"),
        ("network", "Error response from daemon: network qe-missing not found"),
    ],
)
def test_docker_inspect_accepts_real_cli_empty_array_stdout(kind, diagnostic):
    from api_discovery.execution.docker import _docker_inspect_confirms_absent

    result = _result(
        "inspect", ExecutionStatus.FAILED, exit_code=1,
        stderr=diagnostic, stdout="[]\n",
    )
    assert _docker_inspect_confirms_absent(kind, "qe-missing", result)


@pytest.mark.parametrize("stdout", ["[{}]", "[]\nextra", "unexpected output"])
def test_docker_inspect_rejects_unexpected_stdout_even_with_missing_resource_error(stdout):
    from api_discovery.execution.docker import _docker_inspect_confirms_absent

    result = _result(
        "inspect", ExecutionStatus.FAILED, exit_code=1,
        stderr="Error response from daemon: No such container: qe-missing",
        stdout=stdout,
    )
    assert not _docker_inspect_confirms_absent("container", "qe-missing", result)


def test_docker_cleanup_keeps_quiet_window_across_real_cli_absence_output(tmp_path):
    class DelayedContainerProcess(FakeProcessExecutor):
        def __init__(self):
            super().__init__()
            self.inspect_count = 0
            self.rm_count = 0

        def execute(self, request, *, cancel_event=None):
            command = request.command
            if len(command) >= 4 and command[1:3] == ("container", "inspect"):
                self.requests.append((request, cancel_event))
                self.inspect_count += 1
                if self.inspect_count <= 2:
                    return _result(
                        request.execution_id, ExecutionStatus.FAILED, exit_code=1,
                        stderr=f"Error response from daemon: No such container: {command[3]}",
                        stdout="[]\n",
                    )
                if self.inspect_count == 3:
                    return _result(request.execution_id)
                return _result(
                    request.execution_id, ExecutionStatus.FAILED, exit_code=1,
                    stderr=f"Error response from daemon: No such container: {command[3]}",
                    stdout="[]\n",
                )
            if len(command) >= 4 and command[1:3] == ("rm", "--force"):
                self.requests.append((request, cancel_event))
                self.rm_count += 1
                return _result(request.execution_id)
            return super().execute(request, cancel_event=cancel_event)

    process = DelayedContainerProcess()
    executor = DockerExecutor(
        _config(tmp_path, cleanup_timeout_seconds=1.2),
        process_executor=process,
    )

    cleanup = executor._cleanup_container("qe-delayed-cleanup-probe")

    assert cleanup is None
    assert process.inspect_count >= 4
    assert process.rm_count >= 1


def test_docker_inspect_non_failed_status_never_confirms_absence():
    from api_discovery.execution.docker import _docker_inspect_confirms_absent

    assert not _docker_inspect_confirms_absent(
        "container", "qe-missing", _result("inspect", ExecutionStatus.ERROR, error_type="Timeout")
    )


class FakeProcessExecutor:
    def __init__(self, results=None):
        self.requests = []
        self.results = list(results or [])
        self.removed = set()

    def execute(self, request, *, cancel_event=None):
        self.requests.append((request, cancel_event))
        if self.results:
            return self.results.pop(0)
        command = request.command
        if len(command) >= 4 and command[1:3] == ("container", "inspect"):
            name = command[3]
            if name in self.removed:
                return _result(request.execution_id, ExecutionStatus.FAILED, exit_code=1, stderr=f"Error: No such container: {name}")
            return _result(request.execution_id)
        if len(command) >= 4 and command[1:3] == ("rm", "--force"):
            self.removed.add(command[3])
        return _result(request.execution_id)


def _config(root, **kwargs):
    return DockerExecutionConfig(image="python:3.12-slim", workspace_root=str(root), **kwargs)


def _request(cwd, **kwargs):
    return ExecutionRequest(
        "run-123", ("python", "-c", "print('hello')"), str(cwd),
        environment={"MODE": "test"}, **kwargs,
    )


def test_config_rejects_root_and_invalid_resource_bounds(tmp_path):
    with pytest.raises(ValueError, match="non-root"):
        _config(tmp_path, user="0:0")
    with pytest.raises(ValueError, match="cpus"):
        _config(tmp_path, cpus=0)
    with pytest.raises(ValueError, match="pids_limit"):
        _config(tmp_path, pids_limit=0)
    with pytest.raises(ValueError, match="allowlist"):
        _config(tmp_path, docker_environment={"AWS_SECRET_ACCESS_KEY": "secret"})


def test_run_argv_applies_hardening_resource_limits_and_only_workspace_mount(tmp_path):
    process = FakeProcessExecutor()
    executor = DockerExecutor(_config(tmp_path), process_executor=process)
    argv = executor._run_argv(_request(tmp_path), "qe-test-container", "/tmp/qe-env")
    joined = " ".join(argv)
    assert argv[:4] == ("docker", "run", "--pull=never", "--name")
    assert "--network none" in joined
    assert f"--user {executor._config.user}" in joined
    assert "--cap-drop ALL" in joined
    assert "--security-opt no-new-privileges:true" in joined
    assert "--read-only" in argv
    assert "--cpus 1.0" in joined
    assert "--memory 512m" in joined
    assert "--pids-limit 128" in joined
    assert any(part.startswith("/tmp:rw,noexec,nosuid,nodev,size=") for part in argv)
    assert f"type=bind,src={tmp_path.resolve()},dst=/workspace" in argv
    assert not any("docker.sock" in part or "privileged" in part for part in argv)
    assert "--env-file" in argv
    assert argv[-3:] == ("python", "-c", "print('hello')")


def test_execution_request_validates_immutable_network_targets(tmp_path):
    from api_discovery.execution import ExecutionRequest

    with pytest.raises(ValueError, match="immutable 64-character"):
        ExecutionRequest(
            "network-invalid", ("python", "-V"), str(tmp_path),
            network_targets={"service.test": "container-name"},
        )
    with pytest.raises(ValueError, match="DNS hostnames"):
        ExecutionRequest(
            "network-invalid", ("python", "-V"), str(tmp_path),
            network_targets={"Bad Host": "a" * 64},
        )


def test_controlled_network_is_internal_and_removed_after_execution(tmp_path):
    process = FakeProcessExecutor()
    executor = DockerExecutor(_config(tmp_path), process_executor=process)
    request = _request(
        tmp_path,
        network_targets={"service.test": "a" * 64},
    )

    result = executor.execute(request)
    assert result.status is ExecutionStatus.SUCCEEDED
    commands = [item[0].command for item in process.requests]
    create = next(command for command in commands if command[1:3] == ("network", "create"))
    assert "--internal" in create
    assert "--driver" in create and "bridge" in create
    network_name = create[-1]
    connect = next(command for command in commands if command[1:3] == ("network", "connect"))
    assert connect[-2:] == (network_name, "a" * 64)
    assert connect[3:5] == ("--alias", "service.test")
    run = next(command for command in commands if command[1] == "run")
    assert run[run.index("--network") + 1] == network_name
    assert "--network" in run and "none" not in run
    disconnect = next(command for command in commands if command[1:3] == ("network", "disconnect"))
    assert disconnect[-2:] == (network_name, "a" * 64)
    remove = next(command for command in commands if command[1:3] == ("network", "rm"))
    assert remove[-1] == network_name


class NetworkCleanupFaultProcess(FakeProcessExecutor):
    def __init__(self, *, fail_disconnect=0, fail_remove=0, fail_connect_alias=None):
        super().__init__()
        self.fail_disconnect = fail_disconnect
        self.fail_remove = fail_remove
        self.fail_connect_alias = fail_connect_alias
        self.failed_connect = False

    def execute(self, request, *, cancel_event=None):
        command = request.command
        if len(command) >= 3 and command[1:3] == ("network", "connect"):
            alias = command[4]
            if alias == self.fail_connect_alias and not self.failed_connect:
                self.failed_connect = True
                self.requests.append((request, cancel_event))
                return _result(request.execution_id, ExecutionStatus.FAILED,
                               exit_code=1, stderr="target attach failed")
        if len(command) >= 3 and command[1:3] == ("network", "disconnect") and self.fail_disconnect:
            self.fail_disconnect -= 1
            self.requests.append((request, cancel_event))
            return _result(request.execution_id, ExecutionStatus.FAILED,
                           exit_code=1, stderr="daemon unavailable during disconnect")
        if len(command) >= 3 and command[1:3] == ("network", "rm") and self.fail_remove:
            self.fail_remove -= 1
            self.requests.append((request, cancel_event))
            return _result(request.execution_id, ExecutionStatus.FAILED,
                           exit_code=1, stderr="network is still active")
        return super().execute(request, cancel_event=cancel_event)


def test_network_cleanup_failure_is_reported_without_false_success(tmp_path):
    process = NetworkCleanupFaultProcess(fail_disconnect=1, fail_remove=1)
    executor = DockerExecutor(_config(tmp_path), process_executor=process)
    request = _request(tmp_path, network_targets={"service.test": "a" * 64})

    result = executor.execute(request)

    assert result.status is ExecutionStatus.ERROR
    assert result.error_type == "ContainerCleanupError"
    assert "daemon unavailable during disconnect" in result.error_message
    assert "network is still active" in result.error_message
    commands = [item[0].command for item in process.requests]
    assert any(command[1:3] == ("network", "disconnect") for command in commands)
    assert any(command[1:3] == ("network", "rm") for command in commands)


def test_network_setup_cleanup_failure_is_retried_and_reported(tmp_path):
    process = NetworkCleanupFaultProcess(
        fail_disconnect=1, fail_remove=1, fail_connect_alias="b.test",
    )
    executor = DockerExecutor(_config(tmp_path), process_executor=process)
    request = _request(tmp_path, network_targets={
        "a.test": "a" * 64, "b.test": "b" * 64,
    })

    result = executor.execute(request)

    assert result.status is ExecutionStatus.ERROR
    assert "controlled network setup failed" in result.error_message
    assert "cleanup succeeded on retry" in result.error_message
    commands = [item[0].command for item in process.requests]
    assert sum(command[1:3] == ("network", "disconnect") for command in commands) >= 2
    assert sum(command[1:3] == ("network", "rm") for command in commands) >= 2
    assert not any(command[1] == "run" for command in commands)


def test_network_disconnect_only_ignores_confirmed_absence(tmp_path):
    process = FakeProcessExecutor([
        _result("disconnect", ExecutionStatus.FAILED, exit_code=1,
                stderr="endpoint operation failed because daemon is unavailable"),
    ])
    executor = DockerExecutor(_config(tmp_path), process_executor=process)
    request = _request(tmp_path, network_targets={"service.test": "a" * 64})

    error = executor._cleanup_internal_network(
        request, "qe-net-test", (("service.test", "a" * 64),),
    )

    assert error is not None
    assert "endpoint operation failed" in error


def test_working_directory_must_be_inside_workspace(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    executor = DockerExecutor(_config(root), process_executor=FakeProcessExecutor())
    with pytest.raises(ValueError, match="beneath"):
        executor._workspace_location(str(outside))


def test_symlink_escape_is_rejected(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = root / "escape"
    link.symlink_to(outside, target_is_directory=True)
    executor = DockerExecutor(_config(root), process_executor=FakeProcessExecutor())
    with pytest.raises(ValueError, match="beneath"):
        executor._workspace_location(str(link))


def test_workspace_relative_workdir_is_mapped(tmp_path):
    root = tmp_path / "workspace"
    child = root / "project" / "tests"
    child.mkdir(parents=True)
    executor = DockerExecutor(_config(root), process_executor=FakeProcessExecutor())
    assert executor._workspace_location(str(child)) == "/workspace/project/tests"


def test_execute_runs_container_then_always_removes_it(tmp_path):
    process = FakeProcessExecutor()
    executor = DockerExecutor(_config(tmp_path), process_executor=process)
    result = executor.execute(_request(tmp_path))
    assert result.status is ExecutionStatus.SUCCEEDED
    assert len(process.requests) >= 3
    run_request = process.requests[0][0]
    assert run_request.command[1] == "run"
    assert any(item[0].command[1:3] == ("rm", "--force") for item in process.requests)
    assert run_request.execution_id == "run-123"
    assert any(item[0].execution_id.endswith("-rm") for item in process.requests)
    assert run_request.environment == {}
    assert run_request.timeout_seconds == 60.0


def test_cancel_event_is_forwarded_to_container_process(tmp_path):
    from threading import Event
    cancel = Event()
    process = FakeProcessExecutor([_result("run-123", ExecutionStatus.CANCELLED)])
    executor = DockerExecutor(_config(tmp_path), process_executor=process)
    result = executor.execute(_request(tmp_path), cancel_event=cancel)
    assert result.status is ExecutionStatus.CANCELLED
    assert process.requests[0][1] is cancel
    assert any(item[0].command[1:3] == ("container", "inspect") for item in process.requests)


def test_timeout_is_forwarded_and_container_cleanup_still_runs(tmp_path):
    process = FakeProcessExecutor([_result("run-123", ExecutionStatus.TIMED_OUT, exit_code=None)])
    executor = DockerExecutor(_config(tmp_path), process_executor=process)
    result = executor.execute(_request(tmp_path, timeout_seconds=0.25))
    assert result.status is ExecutionStatus.TIMED_OUT
    assert process.requests[0][0].timeout_seconds == 0.25
    assert any(item[0].command[1:3] == ("rm", "--force") for item in process.requests)


def test_cleanup_failure_prevents_false_success(tmp_path):
    process = FakeProcessExecutor([
        _result("run-123"),
        _result("cleanup", ExecutionStatus.FAILED, exit_code=1, stderr="daemon unavailable"),
    ])
    executor = DockerExecutor(_config(tmp_path), process_executor=process)
    result = executor.execute(_request(tmp_path))
    assert result.status is ExecutionStatus.ERROR
    assert result.error_type == "ContainerCleanupError"
    assert "daemon unavailable" in result.error_message


def test_cleanup_failure_does_not_hide_original_execution_failure(tmp_path):
    process = FakeProcessExecutor([
        _result("run-123", ExecutionStatus.FAILED, exit_code=17),
        _result("cleanup", ExecutionStatus.ERROR, exit_code=None, error_type="DockerUnavailable"),
    ])
    executor = DockerExecutor(_config(tmp_path), process_executor=process)
    result = executor.execute(_request(tmp_path))
    assert result.status is ExecutionStatus.FAILED
    assert result.exit_code == 17
    assert result.error_type == "ContainerCleanupError"


def test_workspace_validation_error_returns_structured_error_without_running(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    process = FakeProcessExecutor()
    executor = DockerExecutor(_config(root), process_executor=process)
    result = executor.execute(_request(outside))
    assert result.status is ExecutionStatus.ERROR
    assert result.error_type == "ValueError"
    assert process.requests == []

def test_container_environment_uses_private_file_not_cli_arguments(tmp_path):
    class InspectingProcess(FakeProcessExecutor):
        def execute(self, request, *, cancel_event=None):
            self.requests.append((request, cancel_event))
            if request.command[1] == "run":
                argv = request.command
                env_path = Path(argv[argv.index("--env-file") + 1])
                self.env_content = env_path.read_text()
                self.env_mode = env_path.stat().st_mode & 0o777
                self.env_path = env_path
                assert "secret-value" not in " ".join(argv)
                assert request.environment == {}
            return super().execute(request, cancel_event=cancel_event)

    process = InspectingProcess()
    executor = DockerExecutor(_config(tmp_path), process_executor=process)
    request = ExecutionRequest(
        "run-124", ("python", "-V"), str(tmp_path),
        environment={"PATH": "/container/path", "TOKEN": "secret-value"},
    )
    result = executor.execute(request)
    assert result.status is ExecutionStatus.SUCCEEDED
    assert "PATH=/container/path" in process.env_content
    assert "TOKEN=secret-value" in process.env_content
    assert process.env_mode == 0o600
    assert not process.env_path.exists()


def test_container_environment_rejects_newlines(tmp_path):
    process = FakeProcessExecutor()
    executor = DockerExecutor(_config(tmp_path), process_executor=process)
    request = ExecutionRequest(
        "run-125", ("python", "-V"), str(tmp_path), environment={"TOKEN": "one\ntwo"}
    )
    result = executor.execute(request)
    assert result.status is ExecutionStatus.ERROR
    assert result.error_type == "ValueError"
    assert process.requests == []

def test_docker_environment_is_immutable_and_root_group_is_rejected(tmp_path):
    env = {"PATH": "/usr/bin"}
    config = _config(tmp_path, docker_environment=env)
    env["PATH"] = "/attacker"
    assert config.docker_environment["PATH"] == "/usr/bin"
    with pytest.raises(ValueError, match="non-root"):
        _config(tmp_path, user="10001:0")

def test_docker_daemon_exit_codes_are_runner_errors_not_workload_failures(tmp_path):
    process = FakeProcessExecutor([
        _result("run-123", ExecutionStatus.FAILED, exit_code=125, stderr="image not found"),
        _result("cleanup"),
    ])
    executor = DockerExecutor(_config(tmp_path), process_executor=process)
    result = executor.execute(_request(tmp_path))
    assert result.status is ExecutionStatus.ERROR
    assert result.exit_code is None
    assert result.error_type == "DockerExecutionError"
    assert "image not found" in result.error_message

def test_host_home_directory_cannot_be_mounted_as_workspace(tmp_path):
    with pytest.raises(ValueError, match="host home"):
        DockerExecutor(_config(Path.home()), process_executor=FakeProcessExecutor())

def test_container_environment_key_rejects_newline_injection(tmp_path):
    process = FakeProcessExecutor()
    executor = DockerExecutor(_config(tmp_path), process_executor=process)
    request = ExecutionRequest(
        "run-126", ("python", "-V"), str(tmp_path), environment={"A\nB": "C"}
    )
    result = executor.execute(request)
    assert result.status is ExecutionStatus.ERROR
    assert result.error_type == "ValueError"
    assert process.requests == []

def test_delayed_daemon_container_creation_is_reconciled_after_cli_timeout(tmp_path):
    class DelayedCreateProcess(FakeProcessExecutor):
        def __init__(self):
            super().__init__([_result("run-123", ExecutionStatus.TIMED_OUT)])
            self.inspect_count = 0

        def execute(self, request, *, cancel_event=None):
            command = request.command
            if len(command) >= 4 and command[1:3] == ("container", "inspect"):
                name = command[3]
                self.inspect_count += 1
                if self.inspect_count < 3:
                    self.requests.append((request, cancel_event))
                    return _result(request.execution_id, ExecutionStatus.FAILED, exit_code=1, stderr=f"Error: No such container: {name}")
            return super().execute(request, cancel_event=cancel_event)

    process = DelayedCreateProcess()
    config = _config(tmp_path, cleanup_timeout_seconds=1.5)
    executor = DockerExecutor(config, process_executor=process)
    result = executor.execute(_request(tmp_path, timeout_seconds=0.1))
    assert result.status is ExecutionStatus.TIMED_OUT
    assert result.error_type is None
    assert process.inspect_count >= 4
    assert process.removed


def test_run_scoped_docker_executor_records_container_ownership_and_cleanup(tmp_path):
    registry = ExecutionResourceRegistry(tmp_path / "resource-ledger")
    process = FakeProcessExecutor()
    executor = DockerExecutor(
        _config(tmp_path), process_executor=process, resource_registry=registry
    )
    request = _request(tmp_path, run_id="run-docker")
    result = executor.execute(request)
    assert result.status is ExecutionStatus.SUCCEEDED
    events = registry.events_for_run("run-docker")
    assert [event["event_type"] for event in events] == ["prepared", "started", "absent"]
    identity = events[-1]["identity"]
    assert identity["container_name"].startswith("qe-")
    assert identity["network_name"] is None
    assert identity["labels"]["com.quality-engineering-platform.run-id"] == "run-docker"
    run_command = next(item[0].command for item in process.requests if item[0].command[1] == "run")
    assert "com.quality-engineering-platform.managed=true" in run_command
    assert "com.quality-engineering-platform.run-id=run-docker" in run_command
    assert "com.quality-engineering-platform.execution-id=run-123" in run_command


def test_docker_executor_recovery_adapter_requires_record_and_confirms_absence(tmp_path):
    registry = ExecutionResourceRegistry(tmp_path / "resource-ledger")
    adapter_process = FakeProcessExecutor()
    adapter = DockerExecutorRecoveryAdapter(
        _config(tmp_path), registry, process_executor=adapter_process
    )
    assert not adapter.verify_absent(run_id="run-unrecorded", snapshot={})
    identity = {
        "container_name": "qe-owned-container",
        "network_name": None,
        "docker_executable": "docker",
        "docker_environment_digest": _docker_daemon_fingerprint({"DOCKER_CONTEXT": "default"}),
        "workspace_root": str(tmp_path),
        "labels": {
            "com.quality-engineering-platform.managed": "true",
            "com.quality-engineering-platform.run-id": "run-owned",
            "com.quality-engineering-platform.execution-id": "run-owned-execution",
        },
    }
    registry.append(
        run_id="run-owned", execution_id="run-owned-execution",
        executor_kind="docker", event_type="prepared", identity=identity,
    )
    assert not adapter.verify_absent(run_id="run-owned", snapshot={"run_id": "run-owned"})
    adapter_process.removed.add("qe-owned-container")
    assert adapter.verify_absent(run_id="run-owned", snapshot={"run_id": "run-owned"})


@pytest.mark.parametrize(
    "diagnostic",
    [
        "Cannot connect to the Docker daemon",
        "Cannot connect to the Docker daemon at unix:///var/run/docker.sock: "
        "dial unix /var/run/docker.sock: connect: no such file or directory",
        'context "missing-context" not found: open /tmp/docker/context: no such file or directory',
    ],
)
def test_docker_executor_recovery_adapter_fails_closed_on_daemon_errors(tmp_path, diagnostic):
    class DaemonUnavailable:
        def execute(self, request, *, cancel_event=None):
            return _result(
                request.execution_id, ExecutionStatus.FAILED,
                exit_code=1, stderr=diagnostic,
            )

    registry = ExecutionResourceRegistry(tmp_path / "resource-ledger")
    identity = {
        "container_name": "qe-unknown-container",
        "network_name": None,
        "docker_executable": "docker",
        "docker_environment_digest": _docker_daemon_fingerprint({"DOCKER_CONTEXT": "default"}),
        "workspace_root": str(tmp_path),
        "labels": {
            "com.quality-engineering-platform.managed": "true",
            "com.quality-engineering-platform.run-id": "run-unknown",
            "com.quality-engineering-platform.execution-id": "run-unknown-execution",
        },
    }
    registry.append(
        run_id="run-unknown", execution_id="run-unknown-execution",
        executor_kind="docker", event_type="unknown", identity=identity,
    )
    adapter = DockerExecutorRecoveryAdapter(
        _config(tmp_path), registry, process_executor=DaemonUnavailable()
    )
    assert not adapter.verify_absent(run_id="run-unknown", snapshot={"run_id": "run-unknown"})


def test_docker_recovery_accepts_real_cli_empty_array_stdout_and_waits_quiet_window(tmp_path):
    class EmptyArrayMissingProcess(FakeProcessExecutor):
        def execute(self, request, *, cancel_event=None):
            self.requests.append((request, cancel_event))
            kind = request.command[1]
            name = request.command[-1]
            diagnostic = (
                f"Error response from daemon: No such container: {name}"
                if kind == "container"
                else f"Error response from daemon: network {name} not found"
            )
            return _result(
                request.execution_id, ExecutionStatus.FAILED, exit_code=1,
                stderr=diagnostic, stdout="[]\n",
            )

    registry = ExecutionResourceRegistry(tmp_path / "resource-ledger")
    identity = {
        "container_name": "qe-empty-array-container",
        "network_name": None,
        "docker_executable": "docker",
        "docker_environment_digest": _docker_daemon_fingerprint({"DOCKER_CONTEXT": "default"}),
        "workspace_root": str(tmp_path),
        "labels": {
            "com.quality-engineering-platform.managed": "true",
            "com.quality-engineering-platform.run-id": "run-empty-array",
            "com.quality-engineering-platform.execution-id": "exec-empty-array",
        },
    }
    registry.append(
        run_id="run-empty-array", execution_id="exec-empty-array",
        executor_kind="docker", event_type="unknown", identity=identity,
    )
    process = EmptyArrayMissingProcess()
    adapter = DockerExecutorRecoveryAdapter(
        _config(tmp_path, cleanup_timeout_seconds=0.3),
        registry, process_executor=process,
    )

    assert adapter.verify_absent(
        run_id="run-empty-array", snapshot={"run_id": "run-empty-array"}
    )
    assert len(process.requests) >= 2


def test_docker_cleanup_wraps_inspect_timeout_with_explicit_error_type(tmp_path):
    process = FakeProcessExecutor([
        _result(
            "inspect", ExecutionStatus.TIMED_OUT,
            stderr="Docker inspect command timed out",
            stdout="partial inspect output",
        )
    ])
    executor = DockerExecutor(
        _config(tmp_path, cleanup_timeout_seconds=1.2),
        process_executor=process,
    )

    cleanup = executor._cleanup_container("qe-inspect-timeout")

    assert cleanup is not None
    assert cleanup.status is ExecutionStatus.ERROR
    assert cleanup.error_type == "ContainerCleanupTimeout"
    assert "Docker inspect timed out" in cleanup.error_message
    assert cleanup.stdout == "partial inspect output"
    assert cleanup.stderr == "Docker inspect command timed out"


def test_docker_cleanup_does_not_treat_daemon_socket_failure_as_container_absence(tmp_path):
    process = FakeProcessExecutor([
        _result(
            "inspect", ExecutionStatus.FAILED, exit_code=1,
            stderr="dial unix /var/run/docker.sock: connect: no such file or directory",
        )
    ])
    executor = DockerExecutor(_config(tmp_path), process_executor=process)

    cleanup = executor._cleanup_container("qe-cleanup-probe")

    assert cleanup is not None
    assert cleanup.status is ExecutionStatus.FAILED


def test_run_scoped_docker_executor_requires_resource_registry(tmp_path):
    executor = DockerExecutor(_config(tmp_path), process_executor=FakeProcessExecutor())
    with pytest.raises(ValueError, match="durable resource registry"):
        executor.execute(_request(tmp_path, run_id="run-without-ledger"))


def test_run_scoped_docker_executor_tracks_and_verifies_internal_network(tmp_path):
    class NetworkAwareProcess(FakeProcessExecutor):
        def __init__(self):
            super().__init__()
            self.removed_networks = set()

        def execute(self, request, *, cancel_event=None):
            command = request.command
            if len(command) >= 4 and command[1:3] == ("network", "inspect"):
                name = command[3]
                if name in self.removed_networks:
                    return _result(request.execution_id, ExecutionStatus.FAILED,
                                   exit_code=1, stderr=f"Error: network {name} not found")
                return _result(request.execution_id)
            if len(command) >= 4 and command[1:3] == ("network", "rm"):
                self.removed_networks.add(command[3])
            return super().execute(request, cancel_event=cancel_event)

    registry = ExecutionResourceRegistry(tmp_path / "resource-ledger")
    process = NetworkAwareProcess()
    executor = DockerExecutor(
        _config(tmp_path), process_executor=process, resource_registry=registry
    )
    request = _request(
        tmp_path, run_id="run-network",
        network_targets={"service.test": "a" * 64},
    )
    result = executor.execute(request)
    assert result.status is ExecutionStatus.SUCCEEDED
    events = registry.events_for_run("run-network")
    assert [event["event_type"] for event in events] == ["prepared", "started", "absent"]
    identity = events[-1]["identity"]
    assert identity["network_name"].startswith("qe-net-")
    create = next(item[0].command for item in process.requests
                  if item[0].command[1:3] == ("network", "create"))
    assert "com.quality-engineering-platform.run-id=run-network" in create
    adapter = DockerExecutorRecoveryAdapter(
        _config(tmp_path), registry, process_executor=process
    )
    assert adapter.verify_absent(run_id="run-network", snapshot={"run_id": "run-network"})


def test_docker_recovery_adapter_does_not_ignore_a_remaining_network(tmp_path):
    class NetworkAwareProcess(FakeProcessExecutor):
        def __init__(self):
            super().__init__()
            self.removed_networks = set()

        def execute(self, request, *, cancel_event=None):
            command = request.command
            if len(command) >= 4 and command[1:3] == ("network", "inspect"):
                name = command[3]
                if name in self.removed_networks:
                    return _result(request.execution_id, ExecutionStatus.FAILED,
                                   exit_code=1, stderr=f"Error: network {name} not found")
                return _result(request.execution_id)
            return super().execute(request, cancel_event=cancel_event)

    registry = ExecutionResourceRegistry(tmp_path / "resource-ledger")
    process = NetworkAwareProcess()
    identity = {
        "container_name": "qe-network-container",
        "network_name": "qe-network-resource",
        "docker_executable": "docker",
        "docker_environment_digest": _docker_daemon_fingerprint({"DOCKER_CONTEXT": "default"}),
        "workspace_root": str(tmp_path),
        "labels": {
            "com.quality-engineering-platform.managed": "true",
            "com.quality-engineering-platform.run-id": "run-network-remains",
            "com.quality-engineering-platform.execution-id": "exec-network-remains",
        },
    }
    registry.append(
        run_id="run-network-remains", execution_id="exec-network-remains",
        executor_kind="docker", event_type="unknown", identity=identity,
    )
    process.removed.add(identity["container_name"])
    adapter = DockerExecutorRecoveryAdapter(
        _config(tmp_path), registry, process_executor=process
    )
    assert not adapter.verify_absent(
        run_id="run-network-remains", snapshot={"run_id": "run-network-remains"}
    )
    process.removed_networks.add(identity["network_name"])
    assert adapter.verify_absent(
        run_id="run-network-remains", snapshot={"run_id": "run-network-remains"}
    )


def test_docker_recovery_requires_quiet_window_after_unfinished_launch(tmp_path):
    class DelayedContainerProcess(FakeProcessExecutor):
        def __init__(self):
            super().__init__()
            self.inspect_count = 0

        def execute(self, request, *, cancel_event=None):
            command = request.command
            if len(command) >= 4 and command[1:3] == ("container", "inspect"):
                name = command[3]
                self.inspect_count += 1
                if self.inspect_count < 3:
                    self.requests.append((request, cancel_event))
                    return _result(request.execution_id, ExecutionStatus.FAILED,
                                   exit_code=1, stderr=f"Error: No such container: {name}")
                return _result(request.execution_id)
            return super().execute(request, cancel_event=cancel_event)

    registry = ExecutionResourceRegistry(tmp_path / "resource-ledger")
    identity = {
        "container_name": "qe-delayed-container",
        "network_name": None,
        "docker_executable": "docker",
        "docker_environment_digest": _docker_daemon_fingerprint({"DOCKER_CONTEXT": "default"}),
        "workspace_root": str(tmp_path),
        "labels": {
            "com.quality-engineering-platform.managed": "true",
            "com.quality-engineering-platform.run-id": "run-delayed",
            "com.quality-engineering-platform.execution-id": "exec-delayed",
        },
    }
    registry.append(
        run_id="run-delayed", execution_id="exec-delayed",
        executor_kind="docker", event_type="started", identity=identity,
    )
    process = DelayedContainerProcess()
    adapter = DockerExecutorRecoveryAdapter(
        _config(tmp_path, cleanup_timeout_seconds=0.5),
        registry, process_executor=process,
    )
    assert not adapter.verify_absent(
        run_id="run-delayed", snapshot={"run_id": "run-delayed"}
    )
    assert process.inspect_count >= 3


def test_docker_recovery_rejects_changed_daemon_context(tmp_path):
    registry = ExecutionResourceRegistry(tmp_path / "resource-ledger")
    identity = {
        "container_name": "qe-context-bound-container",
        "network_name": None,
        "docker_executable": "docker",
        "docker_environment_digest": _docker_daemon_fingerprint(
            {"DOCKER_CONTEXT": "old-context"}
        ),
        "workspace_root": str(tmp_path),
        "labels": {
            "com.quality-engineering-platform.managed": "true",
            "com.quality-engineering-platform.run-id": "run-context",
            "com.quality-engineering-platform.execution-id": "exec-context",
        },
    }
    registry.append(
        run_id="run-context", execution_id="exec-context",
        executor_kind="docker", event_type="absent", identity=identity,
    )
    adapter = DockerExecutorRecoveryAdapter(
        _config(tmp_path), registry, process_executor=FakeProcessExecutor()
    )
    assert not adapter.verify_absent(
        run_id="run-context", snapshot={"run_id": "run-context"}
    )

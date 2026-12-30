"""Opt-in real-Docker acceptance probe.

Set QE_DOCKER_INTEGRATION_IMAGE to an image already available locally. The test
never pulls an image and is skipped by default to keep unit tests deterministic.
"""
import os
import shutil
import subprocess

import pytest

from api_discovery.execution import DockerExecutionConfig, DockerExecutor, ExecutionRequest, ExecutionStatus


def test_real_container_security_workspace_and_cleanup(tmp_path, monkeypatch):
    image = os.environ.get("QE_DOCKER_INTEGRATION_IMAGE")
    if not image or not shutil.which("docker"):
        pytest.skip("set QE_DOCKER_INTEGRATION_IMAGE and provide Docker to run the real-container probe")
    inspect = subprocess.run(
        ["docker", "image", "inspect", image], capture_output=True, text=True, check=False
    )
    if inspect.returncode != 0:
        pytest.skip(f"Docker image is not present locally: {image}")

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    executor = DockerExecutor(DockerExecutionConfig(
        image=image, workspace_root=str(workspace),
        cpus=0.5, memory="256m", pids_limit=64,
    ))
    container_name = "qe-p5-2-integration-probe"
    monkeypatch.setattr(executor, "_container_name", lambda _execution_id, _run_id=None: container_name)
    probe = (
        "import os,pathlib; "
        "assert os.getuid()!=0, os.getuid(); "
        "assert os.getgid()!=0, os.getgid(); "
        "assert not os.access('/', os.W_OK), 'root filesystem writable'; "
        "nets=set(os.listdir('/sys/class/net')); "
        "assert nets <= {'lo'}, nets; "
        "pathlib.Path('/workspace/probe.txt').write_text('workspace-ok'); "
        "print('uid='+str(os.getuid())+' nets='+','.join(sorted(nets)))"
    )
    result = executor.execute(ExecutionRequest(
        execution_id="docker-probe", command=("python", "-c", probe),
        working_directory=str(workspace), timeout_seconds=30,
    ))
    assert result.status is ExecutionStatus.SUCCEEDED, result.stderr or result.error_message
    assert "uid=" in result.stdout
    assert (workspace / "probe.txt").read_text() == "workspace-ok"
    after = subprocess.run(
        ["docker", "container", "inspect", container_name],
        capture_output=True, text=True, check=False,
    )
    assert after.returncode != 0, "container should be removed after execution"

def test_real_container_timeout_and_cancellation_are_cleaned(tmp_path):
    import threading

    image = os.environ.get("QE_DOCKER_INTEGRATION_IMAGE")
    if not image or not shutil.which("docker"):
        pytest.skip("set QE_DOCKER_INTEGRATION_IMAGE and provide Docker")
    inspect = subprocess.run(["docker", "image", "inspect", image], capture_output=True, text=True)
    if inspect.returncode != 0:
        pytest.skip(f"Docker image is not present locally: {image}")

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    executor = DockerExecutor(DockerExecutionConfig(
        image=image, workspace_root=str(workspace), cleanup_timeout_seconds=8,
    ))

    timeout_name = "qe-p5-2-timeout-probe"
    executor._container_name = lambda _execution_id, _run_id=None: timeout_name
    timed_out = executor.execute(ExecutionRequest(
        execution_id="timeout-probe", command=("python", "-c", "import time; time.sleep(30)"),
        working_directory=str(workspace), timeout_seconds=0.5,
    ))
    assert timed_out.status is ExecutionStatus.TIMED_OUT
    timeout_inspect = subprocess.run(
        ["docker", "container", "inspect", timeout_name], capture_output=True, text=True
    )
    assert timeout_inspect.returncode != 0, timeout_inspect.stdout

    cancel_name = "qe-p5-2-cancel-probe"
    executor._container_name = lambda _execution_id, _run_id=None: cancel_name
    cancel = threading.Event()
    timer = threading.Timer(0.5, cancel.set)
    timer.start()
    try:
        cancelled = executor.execute(ExecutionRequest(
            execution_id="cancel-probe", command=("python", "-c", "import time; time.sleep(30)"),
            working_directory=str(workspace), timeout_seconds=20,
        ), cancel_event=cancel)
    finally:
        timer.cancel()
        timer.join(timeout=2)
    assert cancelled.status is ExecutionStatus.CANCELLED
    cancel_inspect = subprocess.run(
        ["docker", "container", "inspect", cancel_name], capture_output=True, text=True
    )
    assert cancel_inspect.returncode != 0, cancel_inspect.stdout

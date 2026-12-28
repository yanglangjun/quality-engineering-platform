import sys
from threading import Event, Thread
import time

import pytest

from api_discovery.execution import ExecutionRequest, ExecutionStatus, LocalProcessExecutor


def _request(tmp_path, *command, **kwargs):
    argv = tuple(command) if command else (sys.executable, "-c", "print('ok')")
    return ExecutionRequest("exec-1", argv, str(tmp_path), **kwargs)


def test_request_validates_command_timeout_environment_and_identifier(tmp_path):
    with pytest.raises(ValueError, match="execution_id"):
        ExecutionRequest("../bad", (sys.executable,), str(tmp_path))
    with pytest.raises(ValueError, match="command"):
        _request(tmp_path, "")
    with pytest.raises(ValueError, match="timeout"):
        _request(tmp_path, timeout_seconds=0)
    with pytest.raises(ValueError, match="environment"):
        _request(tmp_path, environment={"BAD=KEY": "x"})


def test_local_executor_captures_stdout_stderr_and_success(tmp_path):
    request = _request(tmp_path, sys.executable, "-c", "import sys; print('out'); print('err', file=sys.stderr)")
    result = LocalProcessExecutor().execute(request)
    assert result.status is ExecutionStatus.SUCCEEDED
    assert result.exit_code == 0
    assert result.stdout.strip() == "out"
    assert result.stderr.strip() == "err"
    assert result.duration_seconds >= 0
    assert result.to_dict()["status"] == "succeeded"


def test_nonzero_exit_is_process_failure_not_test_assertion(tmp_path):
    result = LocalProcessExecutor().execute(_request(tmp_path, sys.executable, "-c", "raise SystemExit(7)"))
    assert result.status is ExecutionStatus.FAILED
    assert result.exit_code == 7


def test_timeout_terminates_process(tmp_path):
    result = LocalProcessExecutor().execute(_request(tmp_path, sys.executable, "-c", "import time; time.sleep(5)", timeout_seconds=0.15))
    assert result.status is ExecutionStatus.TIMED_OUT
    assert result.exit_code is None


def test_cancellation_terminates_process(tmp_path):
    cancel = Event()
    executor = LocalProcessExecutor(poll_interval_seconds=0.01)
    request = _request(tmp_path, sys.executable, "-c", "import time; time.sleep(5)", timeout_seconds=5)
    holder = {}
    thread = Thread(target=lambda: holder.setdefault("result", executor.execute(request, cancel_event=cancel)))
    thread.start()
    time.sleep(0.1)
    cancel.set()
    thread.join(timeout=3)
    assert not thread.is_alive()
    assert holder["result"].status is ExecutionStatus.CANCELLED


def test_launch_error_is_structured(tmp_path):
    result = LocalProcessExecutor().execute(_request(tmp_path, str(tmp_path / "missing-executable")))
    assert result.status is ExecutionStatus.ERROR
    assert result.error_type
    assert result.exit_code is None


def test_output_is_bounded_and_truncation_is_explicit(tmp_path):
    result = LocalProcessExecutor().execute(_request(tmp_path, sys.executable, "-c", "print('abcdefgh')", output_limit_bytes=3))
    assert result.stdout == "abc"
    assert result.stdout_truncated


def test_command_is_not_interpreted_by_a_shell(tmp_path):
    marker = tmp_path / "should-not-exist"
    result = LocalProcessExecutor().execute(_request(tmp_path, sys.executable, "-c", "import sys; print(sys.argv[1])", f"; touch {marker}"))
    assert result.stdout.strip() == f"; touch {marker}"
    assert not marker.exists()


def test_environment_is_explicit_allowlist(tmp_path):
    result = LocalProcessExecutor(base_environment={"ONLY_BASE": "yes"}).execute(
        _request(tmp_path, sys.executable, "-c", "import os; print(os.getenv('ONLY_BASE')); print(os.getenv('PATH'))"))
    assert "yes" in result.stdout
    assert "None" in result.stdout


def test_descendant_holding_output_pipe_cannot_exceed_timeout(tmp_path):
    if __import__("os").name != "posix":
        pytest.skip("POSIX process-group behavior")
    import time
    code = (
        "import subprocess,sys,time; "
        "subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)']); "
        "print('parent-exit', flush=True)"
    )
    request = _request(tmp_path, sys.executable, "-c", code, timeout_seconds=0.4)
    started = time.monotonic()
    result = LocalProcessExecutor(termination_grace_seconds=0.1, poll_interval_seconds=0.01).execute(request)
    elapsed = time.monotonic() - started
    assert result.status is ExecutionStatus.TIMED_OUT
    assert elapsed < 2.0
    assert "parent-exit" in result.stdout


def test_command_rejects_bare_string(tmp_path):
    with pytest.raises(ValueError, match="argument sequence"):
        ExecutionRequest("exec-2", sys.executable, str(tmp_path))


def test_execution_result_rejects_inconsistent_status_and_exit_code():
    from datetime import datetime, timezone
    from api_discovery.execution import ExecutionResult
    now = datetime.now(timezone.utc)
    with pytest.raises(ValueError, match="exit_code 0"):
        ExecutionResult("exec-3", ExecutionStatus.SUCCEEDED, now, now, 0.0, exit_code=2)
    with pytest.raises(ValueError, match="ExecutionStatus"):
        ExecutionResult("exec-3", "succeeded", now, now, 0.0, exit_code=0)

"""Trusted-command local process executor; not a security sandbox."""
from __future__ import annotations

import os
from pathlib import Path
import signal
import subprocess
import time
from datetime import datetime, timezone
from threading import Event
from typing import Mapping

from .models import ExecutionRequest, ExecutionResult, ExecutionStatus


class LocalProcessExecutor:
    """Run explicitly trusted commands without a shell and with bounded output/time."""

    def __init__(self, *, base_environment: Mapping[str, str] | None = None,
                 termination_grace_seconds: float = 0.5, poll_interval_seconds: float = 0.05):
        if termination_grace_seconds < 0 or poll_interval_seconds <= 0:
            raise ValueError("invalid process timing configuration")
        self._base_environment = dict(base_environment or {})
        self._grace = termination_grace_seconds
        self._poll = poll_interval_seconds

    @staticmethod
    def _decode_limited(data: bytes, limit: int) -> tuple[str, bool]:
        truncated = len(data) > limit
        return data[:limit].decode("utf-8", errors="replace"), truncated

    def execute(self, request: ExecutionRequest, *, cancel_event: Event | None = None) -> ExecutionResult:
        started_at = datetime.now(timezone.utc)
        started = time.monotonic()
        process = None
        status = ExecutionStatus.ERROR
        exit_code = None
        stdout = stderr = b""
        error_type = error_message = None
        try:
            cwd = Path(request.working_directory).resolve(strict=True)
            if not cwd.is_dir():
                raise NotADirectoryError(str(cwd))
            env = dict(self._base_environment)
            env.update(request.environment)
            process = subprocess.Popen(
                request.command, cwd=str(cwd), env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                shell=False, start_new_session=(os.name == "posix"),
            )
            deadline = started + request.timeout_seconds
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    status = ExecutionStatus.CANCELLED
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    status = ExecutionStatus.TIMED_OUT
                    break
                try:
                    stdout, stderr = process.communicate(timeout=min(self._poll, remaining))
                    exit_code = process.returncode
                    status = ExecutionStatus.SUCCEEDED if exit_code == 0 else ExecutionStatus.FAILED
                    break
                except subprocess.TimeoutExpired:
                    continue
            if status in (ExecutionStatus.CANCELLED, ExecutionStatus.TIMED_OUT):
                self._terminate(process)
                stdout, stderr = process.communicate()
        except Exception as exc:
            error_type = type(exc).__name__
            error_message = str(exc)
            if process is not None and process.poll() is None:
                self._terminate(process)
                stdout, stderr = process.communicate()
            status = ExecutionStatus.ERROR
        duration = max(0.0, time.monotonic() - started)
        finished_at = datetime.now(timezone.utc)
        out, out_truncated = self._decode_limited(stdout, request.output_limit_bytes)
        err, err_truncated = self._decode_limited(stderr, request.output_limit_bytes)
        return ExecutionResult(
            execution_id=request.execution_id, status=status, exit_code=exit_code,
            started_at=started_at, finished_at=finished_at, duration_seconds=duration,
            stdout=out, stderr=err, stdout_truncated=out_truncated,
            stderr_truncated=err_truncated, error_type=error_type, error_message=error_message,
        )

    def _terminate(self, process: subprocess.Popen) -> None:
        if process.poll() is not None:
            return
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGTERM)
            else:
                process.terminate()
            process.wait(timeout=self._grace)
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            else:
                process.kill()
            process.wait()
        except ProcessLookupError:
            pass

"""Trusted-command local process executor; not a security sandbox."""
from __future__ import annotations

import os
from pathlib import Path
import signal
import subprocess
import time
from datetime import datetime, timezone
from threading import Event, Thread
from typing import Mapping

from .models import ExecutionRequest, ExecutionResult, ExecutionStatus


class LocalProcessExecutor:
    """Run trusted commands without a shell; output is drained with bounded memory."""

    def __init__(self, *, base_environment: Mapping[str, str] | None = None,
                 termination_grace_seconds: float = 0.5, poll_interval_seconds: float = 0.05):
        if termination_grace_seconds < 0 or poll_interval_seconds <= 0:
            raise ValueError("invalid process timing configuration")
        self._base_environment = dict(base_environment or {})
        self._grace = termination_grace_seconds
        self._poll = poll_interval_seconds

    @staticmethod
    def _drain(stream, limit: int, sink: list, truncated: list) -> None:
        size = 0
        while True:
            chunk = stream.read(65536)
            if not chunk:
                break
            remaining = max(0, limit - size)
            if remaining:
                kept = chunk[:remaining]
                sink.append(kept)
                size += len(kept)
            if len(chunk) > remaining:
                truncated[0] = True
        stream.close()

    def execute(self, request: ExecutionRequest, *, cancel_event: Event | None = None) -> ExecutionResult:
        started_at = datetime.now(timezone.utc)
        started = time.monotonic()
        process = None
        status = ExecutionStatus.ERROR
        exit_code = None
        out_parts, err_parts = [], []
        out_truncated, err_truncated = [False], [False]
        error_type = error_message = None
        readers = []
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
            readers = [
                Thread(target=self._drain, args=(process.stdout, request.output_limit_bytes, out_parts, out_truncated), daemon=True),
                Thread(target=self._drain, args=(process.stderr, request.output_limit_bytes, err_parts, err_truncated), daemon=True),
            ]
            for reader in readers:
                reader.start()
            deadline = started + request.timeout_seconds
            while process.poll() is None:
                if cancel_event is not None and cancel_event.is_set():
                    status = ExecutionStatus.CANCELLED
                    break
                if time.monotonic() >= deadline:
                    status = ExecutionStatus.TIMED_OUT
                    break
                time.sleep(self._poll)
            if status in (ExecutionStatus.CANCELLED, ExecutionStatus.TIMED_OUT):
                self._terminate(process)
            else:
                exit_code = process.returncode
                status = ExecutionStatus.SUCCEEDED if exit_code == 0 else ExecutionStatus.FAILED
        except Exception as exc:
            error_type = type(exc).__name__
            error_message = str(exc)
            if process is not None and process.poll() is None:
                self._terminate(process)
            status = ExecutionStatus.ERROR
        finally:
            if process is not None:
                for stream in (process.stdout, process.stderr):
                    if stream and not stream.closed:
                        stream.close()
            for reader in readers:
                reader.join(timeout=2)
        duration = max(0.0, time.monotonic() - started)
        finished_at = datetime.now(timezone.utc)
        stdout = b"".join(out_parts).decode("utf-8", errors="replace")
        stderr = b"".join(err_parts).decode("utf-8", errors="replace")
        return ExecutionResult(
            execution_id=request.execution_id, status=status, exit_code=exit_code,
            started_at=started_at, finished_at=finished_at, duration_seconds=duration,
            stdout=stdout, stderr=stderr, stdout_truncated=out_truncated[0],
            stderr_truncated=err_truncated[0], error_type=error_type, error_message=error_message,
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

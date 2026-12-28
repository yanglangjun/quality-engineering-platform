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
    """Run trusted commands without a shell; capture is bounded and lifecycle-aware."""

    def __init__(self, *, base_environment: Mapping[str, str] | None = None,
                 termination_grace_seconds: float = 0.5, poll_interval_seconds: float = 0.05):
        if termination_grace_seconds < 0 or poll_interval_seconds <= 0:
            raise ValueError("invalid process timing configuration")
        self._base_environment = dict(base_environment or {})
        self._grace = termination_grace_seconds
        self._poll = poll_interval_seconds

    @staticmethod
    def _drain(stream, limit: int, sink: list, truncated: list, done: Event) -> None:
        size = 0
        try:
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
        finally:
            try:
                stream.close()
            finally:
                done.set()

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
        reader_done = [Event(), Event()]
        process_group_id = None
        deadline = started + request.timeout_seconds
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
            if os.name == "posix":
                process_group_id = process.pid
            readers = [
                Thread(target=self._drain, args=(process.stdout, request.output_limit_bytes, out_parts, out_truncated, reader_done[0]), daemon=True),
                Thread(target=self._drain, args=(process.stderr, request.output_limit_bytes, err_parts, err_truncated, reader_done[1]), daemon=True),
            ]
            for reader in readers:
                reader.start()

            while True:
                if cancel_event is not None and cancel_event.is_set():
                    status = ExecutionStatus.CANCELLED
                    break
                if time.monotonic() >= deadline:
                    status = ExecutionStatus.TIMED_OUT
                    break
                # Completion requires both the direct child and inherited output
                # pipes to finish. Descendants may keep those pipes open after the
                # direct child exits, so they are part of the bounded lifecycle.
                child_done = process.poll() is not None
                pipes_done = all(event.is_set() for event in reader_done)
                if child_done and pipes_done:
                    exit_code = process.returncode
                    status = ExecutionStatus.SUCCEEDED if exit_code == 0 else ExecutionStatus.FAILED
                    break
                time.sleep(self._poll)

            if status in (ExecutionStatus.CANCELLED, ExecutionStatus.TIMED_OUT):
                self._terminate_group(process, process_group_id)
                self._wait_readers(reader_done, readers, self._grace + 1.0)
            elif not all(event.is_set() for event in reader_done):
                # Defensive bounded cleanup if a platform's pipe semantics do not
                # deliver EOF after the direct child exits.
                self._terminate_group(process, process_group_id)
                if not self._wait_readers(reader_done, readers, self._grace + 1.0):
                    status = ExecutionStatus.ERROR
                    error_type = "OutputDrainTimeout"
                    error_message = "stdout/stderr pipes did not close after process-group cleanup"
                    exit_code = None
        except Exception as exc:
            error_type = type(exc).__name__
            error_message = str(exc)
            if process is not None:
                self._terminate_group(process, process_group_id)
                self._wait_readers(reader_done, readers, self._grace + 1.0)
            status = ExecutionStatus.ERROR
            exit_code = None
        finally:
            # Do not close a stream from this thread while a reader is blocked in
            # read(); group termination above is what releases inherited pipes.
            for reader in readers:
                reader.join(timeout=0.1)

        duration = max(0.0, time.monotonic() - started)
        finished_at = max(datetime.now(timezone.utc), started_at)
        stdout = b"".join(out_parts).decode("utf-8", errors="replace")
        stderr = b"".join(err_parts).decode("utf-8", errors="replace")
        return ExecutionResult(
            execution_id=request.execution_id, status=status, exit_code=exit_code,
            started_at=started_at, finished_at=finished_at, duration_seconds=duration,
            stdout=stdout, stderr=stderr, stdout_truncated=out_truncated[0],
            stderr_truncated=err_truncated[0], error_type=error_type, error_message=error_message,
        )

    def _wait_readers(self, done: list[Event], readers: list[Thread], timeout: float) -> bool:
        end = time.monotonic() + timeout
        for event in done:
            event.wait(max(0.0, end - time.monotonic()))
        return all(event.is_set() for event in done)

    def _terminate_group(self, process: subprocess.Popen, process_group_id: int | None) -> None:
        if os.name == "posix" and process_group_id is not None:
            try:
                os.killpg(process_group_id, signal.SIGTERM)
            except ProcessLookupError:
                pass
            # Give descendants a short opportunity to close inherited pipes.
            end = time.monotonic() + self._grace
            while time.monotonic() < end and process.poll() is None:
                time.sleep(min(self._poll, max(0.0, end - time.monotonic())))
            try:
                os.killpg(process_group_id, signal.SIGKILL)
            except ProcessLookupError:
                pass
        elif process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=self._grace)
            except subprocess.TimeoutExpired:
                process.kill()
        if process.poll() is None:
            try:
                process.wait(timeout=max(self._grace, 0.1))
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

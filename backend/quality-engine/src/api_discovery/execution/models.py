"""Validated process-execution domain models for P5."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import math
from types import MappingProxyType
import re
from typing import Mapping


class ExecutionStatus(str, Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"
    ERROR = "error"


_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


@dataclass(frozen=True)
class ExecutionRequest:
    execution_id: str
    command: tuple[str, ...]
    working_directory: str
    timeout_seconds: float = 60.0
    environment: Mapping[str, str] = field(default_factory=dict)
    project_id: str | None = None
    revision: str | None = None
    output_limit_bytes: int = 1_048_576
    network_targets: Mapping[str, str] = field(default_factory=dict)
    run_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.execution_id, str) or not _ID_PATTERN.fullmatch(self.execution_id):
            raise ValueError("execution_id must be 1-128 safe ASCII identifier characters")
        if self.run_id is not None and (
            not isinstance(self.run_id, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", self.run_id)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", self.execution_id)
        ):
            raise ValueError("run-scoped execution identifiers must use safe ASCII characters")
        if isinstance(self.command, (str, bytes)):
            raise ValueError("command must be an argument sequence, not a string")
        try:
            command = tuple(self.command)
        except TypeError as exc:
            raise ValueError("command must be an argument sequence") from exc
        if not command or any(not isinstance(part, str) or not part or "\x00" in part for part in command):
            raise ValueError("command must be a non-empty argument vector of non-empty strings without NUL")
        object.__setattr__(self, "command", command)
        if not isinstance(self.working_directory, str) or not self.working_directory:
            raise ValueError("working_directory must be a non-empty path")
        if not isinstance(self.timeout_seconds, (int, float)) or isinstance(self.timeout_seconds, bool) or not math.isfinite(self.timeout_seconds) or self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be a finite positive number")
        if not isinstance(self.output_limit_bytes, int) or isinstance(self.output_limit_bytes, bool) or self.output_limit_bytes < 0:
            raise ValueError("output_limit_bytes must be a non-negative integer")
        env = dict(self.environment)
        for key, value in env.items():
            if not isinstance(key, str) or not key or "=" in key or "\x00" in key:
                raise ValueError("environment keys must be non-empty strings without '=' or NUL")
            if not isinstance(value, str) or "\x00" in value:
                raise ValueError("environment values must be strings without NUL")
        object.__setattr__(self, "environment", MappingProxyType(env))
        targets = dict(self.network_targets)
        for alias, container_id in targets.items():
            if (not isinstance(alias, str) or len(alias) > 253
                    or not re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)(?:\.(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?))*", alias)):
                raise ValueError("network target aliases must be valid lowercase DNS hostnames")
            if not isinstance(container_id, str) or not re.fullmatch(r"[0-9a-f]{64}", container_id):
                raise ValueError("network target containers must use immutable 64-character Docker IDs")
        object.__setattr__(self, "network_targets", MappingProxyType(targets))


@dataclass(frozen=True)
class ExecutionResult:
    execution_id: str
    status: ExecutionStatus
    started_at: datetime
    finished_at: datetime
    duration_seconds: float
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    stdout_truncated: bool = False
    stderr_truncated: bool = False
    error_type: str | None = None
    error_message: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, ExecutionStatus):
            raise ValueError("status must be an ExecutionStatus")
        for name, value in (("started_at", self.started_at), ("finished_at", self.finished_at)):
            if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(f"{name} must be timezone-aware")
        if self.finished_at < self.started_at:
            raise ValueError("finished_at cannot precede started_at")
        if not isinstance(self.duration_seconds, (int, float)) or isinstance(self.duration_seconds, bool) or not math.isfinite(self.duration_seconds) or self.duration_seconds < 0:
            raise ValueError("duration_seconds must be finite and non-negative")
        if self.status is ExecutionStatus.SUCCEEDED and self.exit_code != 0:
            raise ValueError("succeeded execution must have exit_code 0")
        if self.status is ExecutionStatus.FAILED and (not isinstance(self.exit_code, int) or isinstance(self.exit_code, bool) or self.exit_code == 0):
            raise ValueError("failed execution must have a non-zero integer exit_code")
        if self.status in (ExecutionStatus.TIMED_OUT, ExecutionStatus.CANCELLED, ExecutionStatus.ERROR) and self.exit_code is not None:
            raise ValueError("exit_code must be absent when execution did not complete normally")

    def to_dict(self) -> dict:
        return {
            "execution_id": self.execution_id, "status": self.status.value,
            "started_at": self.started_at.isoformat(), "finished_at": self.finished_at.isoformat(),
            "duration_seconds": self.duration_seconds, "exit_code": self.exit_code,
            "stdout": self.stdout, "stderr": self.stderr,
            "stdout_truncated": self.stdout_truncated, "stderr_truncated": self.stderr_truncated,
            "error_type": self.error_type, "error_message": self.error_message,
        }

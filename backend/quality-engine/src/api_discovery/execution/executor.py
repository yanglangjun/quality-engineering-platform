"""Executor abstraction."""
from __future__ import annotations

from threading import Event
from typing import Protocol

from .models import ExecutionRequest, ExecutionResult


class Executor(Protocol):
    def execute(self, request: ExecutionRequest, *, cancel_event: Event | None = None) -> ExecutionResult:
        """Execute a validated request and return its authoritative process result."""

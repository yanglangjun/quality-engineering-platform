"""Platform-managed process execution primitives."""
from .executor import Executor
from .docker import DockerExecutionConfig, DockerExecutor
from .local_process import LocalProcessExecutor
from .resources import (
    ExecutionResourceRegistry, ExecutionResourceRegistryError,
    LocalProcessExecutorRecoveryAdapter,
)
from .docker import DockerExecutorRecoveryAdapter
from .models import ExecutionRequest, ExecutionResult, ExecutionStatus

__all__ = ["Executor", "LocalProcessExecutor", "DockerExecutionConfig", "DockerExecutor", "ExecutionRequest", "ExecutionResult", "ExecutionStatus", "ExecutionResourceRegistry", "ExecutionResourceRegistryError", "LocalProcessExecutorRecoveryAdapter", "DockerExecutorRecoveryAdapter"]

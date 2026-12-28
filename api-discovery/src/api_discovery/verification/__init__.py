"""Platform-managed verification run and result persistence."""
from .models import (
    ArtifactRecord, ExecutionRecord, TestCaseResult, TestReport, VerificationRun,
)
from .repository import (
    JsonVerificationRepository, VerificationRecordConflictError,
    VerificationRecordNotFoundError,
)

__all__ = [
    "ArtifactRecord", "ExecutionRecord", "TestCaseResult", "TestReport",
    "VerificationRun", "JsonVerificationRepository",
    "VerificationRecordConflictError", "VerificationRecordNotFoundError",
]

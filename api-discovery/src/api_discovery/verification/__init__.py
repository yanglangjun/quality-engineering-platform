"""Platform-managed verification run, persistence, and workload generation."""
from .models import (
    ArtifactRecord, ExecutionRecord, TestCaseResult, TestReport, VerificationRun,
)
from .repository import (
    JsonVerificationRepository, VerificationRecordConflictError,
    VerificationRecordNotFoundError,
)
from .http_workload import HttpWorkloadBuilder, HttpWorkloadPolicy, render_manifest
from .dispatch import DispatchResult, VerificationDispatchService
from .junit import (
    JUnitParser, JUnitReportError, VerificationResultReconciliationService,
)
from .service import VerificationRunBundle, VerificationRunService

__all__ = [
    "ArtifactRecord", "ExecutionRecord", "TestCaseResult", "TestReport",
    "VerificationRun", "JsonVerificationRepository",
    "VerificationRecordConflictError", "VerificationRecordNotFoundError",
    "HttpWorkloadBuilder", "HttpWorkloadPolicy", "render_manifest",
    "DispatchResult", "VerificationDispatchService",
    "JUnitParser", "JUnitReportError", "VerificationResultReconciliationService",
    "VerificationRunBundle", "VerificationRunService",
]

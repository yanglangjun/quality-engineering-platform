"""Platform-managed verification run, persistence, and workload generation."""
from .models import (
    ArtifactRecord, ExecutionRecord, FindingEvent, FindingRecord, FixCommitRecord, QualityGateEvaluation, RepairTaskEvent, RepairTaskRecord, RepairTaskWorkflowRecord, RepairVerificationRecord, TestCaseResult, TestReport, VerificationRun,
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
from .execution_tasks import ExecutionTask, ExecutionTaskConflict, ExecutionTaskError, ExecutionTaskNotFound, JsonExecutionTaskRepository
from .durable_execution import DurableExecutionServiceError, DurableRegressionExecutionService
from .quality_gate import QualityGatePolicy, QualityGateService
from .quality_history import QualityHistoryEntry, QualityHistoryService, RevisionQualityComparison
from .findings import FindingService
from .repair_tasks import RepairTaskService
from .repair_operations import RepairOperationsService, RepairOperationsSummary, RepairTaskOperationalEntry
from .quality_feedback import QualityFeedbackService, QualityFeedbackTimeline, RevisionQualityFeedback
from .ci_status import CIQualityGateStatus, QualityGateStatusService
from .independent import IndependentVerificationRecord, JsonIndependentVerificationRepository

__all__ = [
    "ArtifactRecord", "ExecutionRecord", "FindingEvent", "FindingRecord", "QualityGateEvaluation", "TestCaseResult", "TestReport",
    "VerificationRun", "RepairTaskRecord", "RepairTaskEvent", "RepairTaskWorkflowRecord", "FixCommitRecord", "RepairVerificationRecord", "JsonVerificationRepository",
    "VerificationRecordConflictError", "VerificationRecordNotFoundError",
    "HttpWorkloadBuilder", "HttpWorkloadPolicy", "render_manifest",
    "DispatchResult", "VerificationDispatchService",
    "JUnitParser", "JUnitReportError", "VerificationResultReconciliationService",
    "VerificationRunBundle", "VerificationRunService", "QualityGatePolicy", "QualityGateService",
    "QualityHistoryEntry", "QualityHistoryService", "RevisionQualityComparison", "FindingService", "RepairTaskService",
    "RepairOperationsService", "RepairOperationsSummary", "RepairTaskOperationalEntry",
    "QualityFeedbackService", "QualityFeedbackTimeline", "RevisionQualityFeedback",
    "CIQualityGateStatus", "QualityGateStatusService",
    "ExecutionTask", "ExecutionTaskConflict", "ExecutionTaskError", "ExecutionTaskNotFound",
    "JsonExecutionTaskRepository", "DurableExecutionServiceError", "DurableRegressionExecutionService",
    "IndependentVerificationRecord", "JsonIndependentVerificationRepository",
]

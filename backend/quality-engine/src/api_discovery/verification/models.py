"""Immutable domain records for platform-managed verification runs (P5.3.1)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
import re
import math
from typing import Any, Iterable

from api_discovery.execution.models import ExecutionStatus

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA256 = re.compile(r"^[a-f0-9]{64}$")
_RUN_STATUSES = {"queued", "running", "completed", "failed", "timed_out", "cancelled", "error"}
_TERMINAL = _RUN_STATUSES - {"queued", "running"}
_OUTCOMES = {"passed", "failed", "error", "skipped", "unknown"}


def _id(value: str, name: str) -> None:
    if not isinstance(value, str) or not _ID.fullmatch(value) or value in {".", ".."}:
        raise ValueError(f"{name} must be a safe 1-128 character identifier")


def _time(value: datetime, name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")


def _strings(values: tuple[str, ...], name: str, *, unique: bool = True) -> tuple[str, ...]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Iterable):
        raise ValueError(f"{name} must be an iterable of strings, not a string or bytes value")
    result = tuple(values)
    if any(not isinstance(v, str) or not v.strip() for v in result):
        raise ValueError(f"{name} must contain non-empty strings")
    if unique and len(result) != len(set(result)):
        raise ValueError(f"{name} must be unique")
    return result


@dataclass(frozen=True, slots=True)
class VerificationRun:
    """One immutable-revision verification request with a guarded lifecycle."""
    run_id: str
    project_id: str
    revision: str
    case_ids: tuple[str, ...]
    status: str = "queued"
    created_at: datetime = field(default_factory=lambda: datetime.now().astimezone())
    started_at: datetime | None = None
    finished_at: datetime | None = None
    execution_id: str | None = None
    report_id: str | None = None
    diagnostics: tuple[str, ...] = ()
    updated_at: datetime | None = None
    # Optional V3.4 plan linkage; absent on legacy P5 runs.
    plan_id: str | None = None
    diff_id: str | None = None
    attempt_number: int | None = None
    triggered_by: str | None = None
    recovery_event_id: str | None = None
    recovery_operation_id: str | None = None

    def __post_init__(self):
        _id(self.run_id, "run_id")
        if not isinstance(self.project_id, str) or not self.project_id.strip():
            raise ValueError("project_id must not be empty")
        if not isinstance(self.revision, str) or not self.revision.strip():
            raise ValueError("revision must not be empty")
        cases = _strings(self.case_ids, "case_ids")
        if not cases:
            raise ValueError("a verification run must select at least one case")
        for case_id in cases:
            _id(case_id, "case_id")
        object.__setattr__(self, "case_ids", cases)
        if self.status not in _RUN_STATUSES:
            raise ValueError(f"unsupported run status: {self.status}")
        _time(self.created_at, "created_at")
        updated = self.updated_at or self.created_at
        _time(updated, "updated_at")
        object.__setattr__(self, "updated_at", updated)
        if self.started_at is not None:
            _time(self.started_at, "started_at")
            if self.started_at < self.created_at:
                raise ValueError("started_at cannot precede created_at")
        recovery_queued_close = (
            self.status == "error" and self.started_at is None
            and self.recovery_event_id is not None
            and self.recovery_operation_id is not None
        )
        if self.finished_at is not None:
            _time(self.finished_at, "finished_at")
            if self.started_at is None and not recovery_queued_close:
                raise ValueError("finished_at requires started_at unless closed by queued-run recovery")
            if self.started_at is not None and self.finished_at < self.started_at:
                raise ValueError("finished_at cannot precede started_at")
        if self.status == "queued" and (self.started_at is not None or self.finished_at is not None):
            raise ValueError("queued run cannot have started_at or finished_at")
        if self.status == "running" and (self.started_at is None or self.finished_at is not None):
            raise ValueError("running run requires started_at and no finished_at")
        if self.status in _TERMINAL and self.finished_at is None:
            raise ValueError("terminal run requires finished_at")
        if self.status in _TERMINAL and self.started_at is None and not recovery_queued_close:
            raise ValueError("terminal run requires started_at unless closed by queued-run recovery")
        for name in ("execution_id", "report_id", "plan_id", "diff_id", "recovery_event_id", "recovery_operation_id"):
            value = getattr(self, name)
            if value is not None:
                _id(value, name)
        if self.attempt_number is not None and (
            not isinstance(self.attempt_number, int) or isinstance(self.attempt_number, bool)
            or self.attempt_number < 1
        ):
            raise ValueError("attempt_number must be a positive integer")
        if self.triggered_by is not None and (
            not isinstance(self.triggered_by, str) or not self.triggered_by.strip()
        ):
            raise ValueError("triggered_by must be a non-empty string")
        if self.plan_id is None and any(v is not None for v in (self.diff_id, self.attempt_number, self.triggered_by)):
            raise ValueError("plan linkage fields require plan_id")
        if self.plan_id is not None and any(v is None for v in (self.diff_id, self.attempt_number, self.triggered_by)):
            raise ValueError("plan-linked runs require diff_id, attempt_number, and triggered_by")
        object.__setattr__(self, "diagnostics", _strings(self.diagnostics, "diagnostics", unique=False))


@dataclass(frozen=True, slots=True)
class ExecutionRecord:
    """Persisted process invocation; process status is not a test outcome."""
    execution_id: str
    run_id: str
    executor_kind: str
    command: tuple[str, ...]
    process_status: ExecutionStatus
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
    artifact_ids: tuple[str, ...] = ()

    def __post_init__(self):
        _id(self.execution_id, "execution_id"); _id(self.run_id, "run_id")
        if not self.executor_kind.strip():
            raise ValueError("executor_kind must not be empty")
        command = _strings(self.command, "command", unique=False)
        if not command:
            raise ValueError("command must not be empty")
        object.__setattr__(self, "command", command)
        if not isinstance(self.process_status, ExecutionStatus):
            raise ValueError("process_status must be an ExecutionStatus")
        _time(self.started_at, "started_at"); _time(self.finished_at, "finished_at")
        if self.finished_at < self.started_at:
            raise ValueError("finished_at cannot precede started_at")
        if isinstance(self.duration_seconds, bool) or not isinstance(self.duration_seconds, (int, float)) or not math.isfinite(self.duration_seconds) or self.duration_seconds < 0:
            raise ValueError("duration_seconds must be a finite non-negative number")
        if self.exit_code is not None and (not isinstance(self.exit_code, int) or isinstance(self.exit_code, bool)):
            raise ValueError("exit_code must be an integer or None")
        if self.process_status is ExecutionStatus.SUCCEEDED and self.exit_code != 0:
            raise ValueError("succeeded process requires exit_code 0")
        if self.process_status is ExecutionStatus.FAILED and (self.exit_code is None or self.exit_code == 0):
            raise ValueError("failed process requires non-zero exit_code")
        if self.process_status in {ExecutionStatus.TIMED_OUT, ExecutionStatus.CANCELLED, ExecutionStatus.ERROR} and self.exit_code is not None:
            raise ValueError("incomplete process must not have exit_code")
        object.__setattr__(self, "artifact_ids", _strings(self.artifact_ids, "artifact_ids"))


@dataclass(frozen=True, slots=True)
class TestCaseResult:
    """Validated per-case outcome from a future report parser; never inferred from exit code."""
    __test__ = False
    result_id: str
    run_id: str
    case_id: str
    outcome: str
    duration_seconds: float = 0.0
    message: str | None = None
    traceback: str | None = None
    report_identity: str | None = None

    def __post_init__(self):
        for name in ("result_id", "run_id", "case_id"):
            _id(getattr(self, name), name)
        if self.outcome not in _OUTCOMES:
            raise ValueError(f"unsupported case outcome: {self.outcome}")
        if isinstance(self.duration_seconds, bool) or not isinstance(self.duration_seconds, (int, float)) or not math.isfinite(self.duration_seconds) or self.duration_seconds < 0:
            raise ValueError("duration_seconds must be a finite non-negative number")
        if self.report_identity is not None and not self.report_identity.strip():
            raise ValueError("report_identity must not be empty")


@dataclass(frozen=True, slots=True)
class TestReport:
    """Parser-produced report summary; counts are reconciled against case results."""
    __test__ = False
    report_id: str
    run_id: str
    source_artifact_id: str
    parser_version: str
    counts: dict[str, int]
    suite_diagnostics: tuple[str, ...] = ()
    parsed_at: datetime = field(default_factory=lambda: datetime.now().astimezone())

    def __post_init__(self):
        for name in ("report_id", "run_id", "source_artifact_id"):
            _id(getattr(self, name), name)
        if not self.parser_version.strip():
            raise ValueError("parser_version must not be empty")
        if set(self.counts) - _OUTCOMES:
            raise ValueError("counts contain an unsupported outcome")
        if any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in self.counts.values()):
            raise ValueError("report counts must be non-negative integers")
        object.__setattr__(self, "counts", dict(sorted(self.counts.items())))
        object.__setattr__(self, "suite_diagnostics", _strings(self.suite_diagnostics, "suite_diagnostics", unique=False))
        _time(self.parsed_at, "parsed_at")


@dataclass(frozen=True, slots=True)
class QualityGateEvaluation:
    """Immutable, traceable quality-gate decision for one project revision."""
    evaluation_id: str
    run_id: str
    project_id: str
    revision: str
    policy_id: str
    policy_version: str
    decision: str
    selected_case_count: int
    evaluated_case_count: int
    counts: dict[str, int]
    pass_rate: float
    minimum_pass_rate: float
    max_failed_cases: int
    max_error_cases: int
    max_skipped_cases: int
    reasons: tuple[str, ...]
    evaluated_at: datetime = field(default_factory=lambda: datetime.now().astimezone())

    def __post_init__(self):
        for name in ("evaluation_id", "run_id"):
            _id(getattr(self, name), name)
        for name in ("project_id", "revision", "policy_id", "policy_version"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must not be empty")
        if self.decision not in {"passed", "failed", "inconclusive"}:
            raise ValueError("unsupported quality-gate decision")
        for name in ("selected_case_count", "evaluated_case_count"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if self.evaluated_case_count > self.selected_case_count:
            raise ValueError("evaluated cases cannot exceed selected cases")
        if set(self.counts) - _OUTCOMES:
            raise ValueError("quality-gate counts contain an unsupported outcome")
        if any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in self.counts.values()):
            raise ValueError("quality-gate counts must be non-negative integers")
        if sum(self.counts.values()) != self.evaluated_case_count:
            raise ValueError("quality-gate counts must equal evaluated_case_count")
        for name in ("pass_rate", "minimum_pass_rate"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError(f"{name} must be between 0 and 1")
        for name in ("max_failed_cases", "max_error_cases", "max_skipped_cases"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        expected_rate = self.counts.get("passed", 0) / self.selected_case_count if self.selected_case_count else 0.0
        if abs(self.pass_rate - expected_rate) > 1e-12:
            raise ValueError("pass_rate does not match persisted counts")
        object.__setattr__(self, "counts", dict(sorted(self.counts.items())))
        object.__setattr__(self, "reasons", _strings(self.reasons, "reasons", unique=False))
        if not self.reasons:
            raise ValueError("quality-gate evaluation requires at least one reason")
        _time(self.evaluated_at, "evaluated_at")



@dataclass(frozen=True, slots=True)
class RepairTaskRecord:
    """Immutable, evidence-backed repair task draft derived from a finding."""
    task_id: str
    finding_id: str
    finding_version: int
    project_id: str
    revision: str
    run_id: str
    case_id: str | None
    title: str
    description: str
    severity: str
    evidence_artifact_ids: tuple[str, ...]
    confirmed_facts: tuple[str, ...]
    code_location_clues: tuple[str, ...]
    root_cause_hypotheses: tuple[str, ...]
    hypothesis_confidence: float | None
    fix_suggestions: tuple[str, ...]
    acceptance_criteria: tuple[str, ...]
    created_by: str
    created_at: datetime = field(default_factory=lambda: datetime.now().astimezone())

    def __post_init__(self):
        for name in ("task_id", "finding_id", "run_id"):
            _id(getattr(self, name), name)
        if not isinstance(self.finding_version, int) or isinstance(self.finding_version, bool) or self.finding_version < 1:
            raise ValueError("finding_version must be a positive integer")
        for name in ("project_id", "revision", "title", "description", "created_by"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must not be empty")
        if self.case_id is not None:
            _id(self.case_id, "case_id")
        if self.severity not in {"critical", "high", "medium", "low", "info"}:
            raise ValueError("unsupported repair task severity")
        for name in ("evidence_artifact_ids", "confirmed_facts", "code_location_clues",
                     "root_cause_hypotheses", "fix_suggestions", "acceptance_criteria"):
            values = _strings(getattr(self, name), name)
            object.__setattr__(self, name, values)
        if not self.confirmed_facts:
            raise ValueError("repair task requires at least one confirmed fact")
        if not self.acceptance_criteria:
            raise ValueError("repair task requires at least one acceptance criterion")
        confidence = self.hypothesis_confidence
        if confidence is not None and (
            isinstance(confidence, bool) or not isinstance(confidence, (int, float))
            or not math.isfinite(confidence) or not 0 <= confidence <= 1
        ):
            raise ValueError("hypothesis_confidence must be between 0 and 1")
        if self.root_cause_hypotheses and confidence is None:
            raise ValueError("root cause hypotheses require an explicit confidence")
        _time(self.created_at, "created_at")


@dataclass(frozen=True, slots=True)
class FixCommitRecord:
    """Immutable association between a repair task and a claimed source-control fix."""
    fix_id: str
    task_id: str
    finding_id: str
    project_id: str
    source_revision: str
    commit_sha: str
    fix_revision: str
    description: str
    linked_by: str
    linked_at: datetime = field(default_factory=lambda: datetime.now().astimezone())

    def __post_init__(self):
        for name in ("fix_id", "task_id", "finding_id"):
            _id(getattr(self, name), name)
        for name in ("project_id", "source_revision", "fix_revision", "description", "linked_by"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must not be empty")
        if not isinstance(self.commit_sha, str) or not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", self.commit_sha):
            raise ValueError("commit_sha must be a full lowercase 40- or 64-character Git object ID")
        _time(self.linked_at, "linked_at")


@dataclass(frozen=True, slots=True)
class RepairVerificationRecord:
    """Immutable association between a fix and its persisted regression gate result."""
    verification_id: str
    fix_id: str
    task_id: str
    finding_id: str
    project_id: str
    source_revision: str
    fix_revision: str
    run_id: str
    evaluation_id: str
    decision: str
    recorded_by: str
    note: str = ""
    recorded_at: datetime = field(default_factory=lambda: datetime.now().astimezone())

    def __post_init__(self):
        for name in ("verification_id", "fix_id", "task_id", "finding_id", "run_id", "evaluation_id"):
            _id(getattr(self, name), name)
        for name in ("project_id", "source_revision", "fix_revision", "recorded_by"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must not be empty")
        if self.decision not in {"passed", "failed", "inconclusive"}:
            raise ValueError("unsupported repair verification decision")
        if not isinstance(self.note, str):
            raise ValueError("note must be a string")
        _time(self.recorded_at, "recorded_at")

    @property
    def passed(self) -> bool:
        return self.decision == "passed"


@dataclass(frozen=True, slots=True)
class RepairTaskEvent:
    """Append-only workflow event and complete task-workflow snapshot."""
    event_id: str
    task_id: str
    sequence: int
    event_type: str
    actor: str
    status: str
    assignee: str | None = None
    progress_percent: int = 0
    note: str = ""
    fix_id: str | None = None
    verification_id: str | None = None
    occurred_at: datetime = field(default_factory=lambda: datetime.now().astimezone())

    def __post_init__(self):
        for name in ("event_id", "task_id"):
            _id(getattr(self, name), name)
        if not isinstance(self.sequence, int) or isinstance(self.sequence, bool) or self.sequence < 1:
            raise ValueError("repair task event sequence must be a positive integer")
        if self.event_type not in {"created", "claimed", "started", "progress_updated", "blocked", "resumed", "submitted_for_review", "changes_requested", "verified"}:
            raise ValueError("unsupported repair task event type")
        if not isinstance(self.actor, str) or not self.actor.strip():
            raise ValueError("actor must not be empty")
        if self.status not in {"open", "claimed", "in_progress", "blocked", "in_review", "verified"}:
            raise ValueError("unsupported repair task workflow status")
        if self.assignee is not None and (not isinstance(self.assignee, str) or not self.assignee.strip()):
            raise ValueError("assignee must be a non-empty string")
        if not isinstance(self.progress_percent, int) or isinstance(self.progress_percent, bool) or not 0 <= self.progress_percent <= 100:
            raise ValueError("progress_percent must be an integer from 0 to 100")
        if not isinstance(self.note, str):
            raise ValueError("note must be a string")
        for name in ("fix_id", "verification_id"):
            value = getattr(self, name)
            if value is not None:
                _id(value, name)
        _time(self.occurred_at, "occurred_at")


@dataclass(frozen=True, slots=True)
class RepairTaskWorkflowRecord:
    """Current workflow projection derived from append-only events."""
    task_id: str
    project_id: str
    status: str
    assignee: str | None
    progress_percent: int
    version: int
    fix_id: str | None
    verification_id: str | None
    created_at: datetime
    updated_at: datetime
    updated_by: str


@dataclass(frozen=True, slots=True)
class FindingEvent:
    """Append-only lifecycle event carrying a complete finding snapshot."""
    event_id: str
    finding_id: str
    sequence: int
    event_type: str
    actor: str
    note: str
    project_id: str
    revision: str
    run_id: str
    case_id: str | None
    title: str
    description: str
    severity: str
    status: str
    evidence_artifact_ids: tuple[str, ...] = ()
    resolution: str | None = None
    occurred_at: datetime = field(default_factory=lambda: datetime.now().astimezone())

    def __post_init__(self):
        for name in ("event_id", "finding_id", "run_id"):
            _id(getattr(self, name), name)
        if not isinstance(self.sequence, int) or isinstance(self.sequence, bool) or self.sequence < 1:
            raise ValueError("finding event sequence must be a positive integer")
        if self.event_type not in {"created", "acknowledged", "resolved", "reopened", "updated"}:
            raise ValueError("unsupported finding event type")
        for name in ("actor", "project_id", "revision", "title", "description"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must not be empty")
        if not isinstance(self.note, str):
            raise ValueError("note must be a string")
        if self.case_id is not None:
            _id(self.case_id, "case_id")
        if self.severity not in {"critical", "high", "medium", "low", "info"}:
            raise ValueError("unsupported finding severity")
        if self.status not in {"open", "acknowledged", "resolved"}:
            raise ValueError("unsupported finding status")
        if self.event_type == "created" and (self.sequence != 1 or self.status != "open"):
            raise ValueError("created event must be sequence 1 with open status")
        if self.status == "resolved" and (not isinstance(self.resolution, str) or not self.resolution.strip()):
            raise ValueError("resolved finding requires a resolution")
        if self.status != "resolved" and self.resolution is not None:
            raise ValueError("only resolved findings may carry a resolution")
        object.__setattr__(self, "evidence_artifact_ids", _strings(self.evidence_artifact_ids, "evidence_artifact_ids"))
        for artifact_id in self.evidence_artifact_ids:
            _id(artifact_id, "evidence_artifact_id")
        _time(self.occurred_at, "occurred_at")


@dataclass(frozen=True, slots=True)
class FindingRecord:
    """Current read model projected from the latest append-only finding event."""
    finding_id: str
    project_id: str
    revision: str
    run_id: str
    case_id: str | None
    title: str
    description: str
    severity: str
    status: str
    evidence_artifact_ids: tuple[str, ...]
    resolution: str | None
    version: int
    created_at: datetime
    updated_at: datetime
    created_by: str
    updated_by: str


@dataclass(frozen=True, slots=True)
class ArtifactRecord:
    """Metadata for a bounded run-scoped artifact stored beneath an artifact root."""
    artifact_id: str
    run_id: str
    kind: str
    relative_path: str
    media_type: str
    size_bytes: int
    sha256: str
    created_at: datetime = field(default_factory=lambda: datetime.now().astimezone())
    execution_id: str | None = None

    def __post_init__(self):
        for name in ("artifact_id", "run_id"):
            _id(getattr(self, name), name)
        if self.execution_id is not None:
            _id(self.execution_id, "execution_id")
        if not self.kind.strip() or not self.media_type.strip():
            raise ValueError("kind and media_type must not be empty")
        path = self.relative_path.replace("\\", "/")
        if not path or path.startswith("/") or any(part in {"", ".", ".."} for part in path.split("/")):
            raise ValueError("relative_path must be a normalized safe relative path")
        if ":" in path.split("/")[0]:
            raise ValueError("relative_path must not contain a drive prefix")
        object.__setattr__(self, "relative_path", path)
        if not isinstance(self.size_bytes, int) or isinstance(self.size_bytes, bool) or self.size_bytes < 0:
            raise ValueError("size_bytes must be a non-negative integer")
        if not isinstance(self.sha256, str) or not _SHA256.fullmatch(self.sha256):
            raise ValueError("sha256 must be a lowercase 64-character SHA-256 digest")
        _time(self.created_at, "created_at")


def record_to_dict(record: Any) -> dict[str, Any]:
    data = asdict(record)
    for key, value in tuple(data.items()):
        if isinstance(value, Enum):
            data[key] = value.value
        elif isinstance(value, datetime):
            data[key] = value.isoformat()
    return data


def record_from_dict(record_type: type, data: dict[str, Any]):
    values = dict(data)
    for key in ("created_at", "updated_at", "started_at", "finished_at", "parsed_at", "evaluated_at", "occurred_at", "linked_at", "recorded_at"):
        if values.get(key) is not None:
            values[key] = datetime.fromisoformat(values[key])
    for key in ("case_ids", "diagnostics", "command", "artifact_ids", "suite_diagnostics", "reasons", "evidence_artifact_ids"):
        if key in values and not isinstance(values[key], (str, bytes)):
            values[key] = tuple(values[key])
    if record_type is RepairTaskRecord:
        for key in ("evidence_artifact_ids", "confirmed_facts", "code_location_clues", "root_cause_hypotheses", "fix_suggestions", "acceptance_criteria"):
            values[key] = tuple(values.get(key, ()))
    if record_type is FindingEvent:
        values["evidence_artifact_ids"] = tuple(values.get("evidence_artifact_ids", ()))
    if record_type is ExecutionRecord:
        values["process_status"] = ExecutionStatus(values["process_status"])
    return record_type(**values)

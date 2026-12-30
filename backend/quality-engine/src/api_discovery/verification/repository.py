"""Atomic single-host JSON persistence for P5.3 verification records."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import tempfile
from typing import TypeVar

from .models import (
    ArtifactRecord, ExecutionRecord, FindingEvent, FindingRecord, FixCommitRecord, QualityGateEvaluation, RepairTaskEvent, RepairTaskRecord, RepairVerificationRecord, TestCaseResult, TestReport, VerificationRun,
    record_from_dict, record_to_dict,
)

VERIFICATION_FORMAT_VERSION = 1
T = TypeVar("T")
_TYPES = {
    "runs": (VerificationRun, "run_id"),
    "executions": (ExecutionRecord, "execution_id"),
    "case-results": (TestCaseResult, "result_id"),
    "reports": (TestReport, "report_id"),
    "artifacts": (ArtifactRecord, "artifact_id"),
    "quality-gates": (QualityGateEvaluation, "evaluation_id"),
    "finding-events": (FindingEvent, "event_id"),
    "repair-tasks": (RepairTaskRecord, "task_id"),
    "repair-task-events": (RepairTaskEvent, "event_id"),
    "fix-commits": (FixCommitRecord, "fix_id"),
    "repair-verifications": (RepairVerificationRecord, "verification_id"),
}
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class VerificationRecordNotFoundError(FileNotFoundError):
    pass


class VerificationRecordConflictError(RuntimeError):
    pass


class JsonVerificationRepository:
    """One JSON document per record; locks serialize each record's full write cycle.

    Guarantees are for a single host and a filesystem that supports the relevant
    OS locking and atomic replace semantics. This is not distributed coordination.
    """

    def __init__(self, root: Path | str = Path(".workspace/verification")):
        self.root = Path(root)
        for directory in _TYPES:
            setattr(self, directory.replace("-", "_"), self.root / directory)

    def save_run(self, record: VerificationRun, *, expected_updated_at: datetime | None = None) -> Path:
        return self._save("runs", record, expected_updated_at=expected_updated_at, mutable=True)

    def _save_recovered_run(self, record: VerificationRun, *, expected_updated_at: datetime) -> Path:
        return self._save("runs", record, expected_updated_at=expected_updated_at,
                          mutable=True, recovery_authorized=True)

    def save_execution(self, record: ExecutionRecord) -> Path:
        self.load_run(record.run_id)
        return self._save("executions", record)

    def save_case_result(self, record: TestCaseResult) -> Path:
        run_path = self._path("runs", record.run_id)
        with self._lock(run_path):
            run = self.load_run(record.run_id)
            if record.case_id not in run.case_ids:
                raise ValueError("case result case_id is not selected by its run")
            if any(item.case_id == record.case_id for item in self.list_case_results(record.run_id)):
                raise VerificationRecordConflictError("a result already exists for this run/case")
            return self._save("case-results", record)

    def save_report(self, record: TestReport) -> Path:
        run_path = self._path("runs", record.run_id)
        with self._lock(run_path):
            run = self.load_run(record.run_id)
            artifact = self.load_artifact(record.source_artifact_id)
            if artifact.run_id != record.run_id:
                raise ValueError("report source artifact belongs to a different run")
            results = self.list_case_results(record.run_id)
            result_cases = [item.case_id for item in results]
            if len(result_cases) != len(set(result_cases)) or set(result_cases) != set(run.case_ids):
                raise ValueError("report requires exactly one persisted result for every selected case")
            actual = {}
            for item in results:
                actual[item.outcome] = actual.get(item.outcome, 0) + 1
            expected = {key: value for key, value in record.counts.items() if value}
            if actual != expected:
                raise ValueError("report counts do not reconcile with persisted case results")
            return self._save("reports", record)

    def save_gate_evaluation(self, record: QualityGateEvaluation) -> Path:
        run = self.load_run(record.run_id)
        if run.project_id != record.project_id or run.revision != record.revision:
            raise ValueError("quality-gate evaluation project/revision must match its run")
        return self._save("quality-gates", record)

    def load_gate_evaluation(self, record_id: str) -> QualityGateEvaluation:
        return self._load("quality-gates", record_id)

    def list_gate_evaluations(self, run_id: str) -> tuple[QualityGateEvaluation, ...]:
        return tuple(item for item in self._list("quality-gates") if item.run_id == run_id)


    def save_repair_task(self, record: RepairTaskRecord) -> Path:
        if not isinstance(record, RepairTaskRecord):
            raise TypeError("repair-tasks requires RepairTaskRecord")
        events = self.list_finding_events(record.finding_id)
        if not events:
            raise ValueError("repair task source finding does not exist")
        latest = events[-1]
        if (latest.sequence, latest.project_id, latest.revision, latest.run_id, latest.case_id) != (
            record.finding_version, record.project_id, record.revision, record.run_id, record.case_id
        ):
            raise VerificationRecordConflictError("repair task source finding version or provenance is stale")
        return self._save("repair-tasks", record)

    def load_repair_task(self, task_id: str) -> RepairTaskRecord:
        return self._load("repair-tasks", task_id)

    def list_repair_tasks(self, project_id: str) -> tuple[RepairTaskRecord, ...]:
        return tuple(sorted(
            (item for item in self._list("repair-tasks") if item.project_id == project_id),
            key=lambda item: (item.created_at, item.task_id), reverse=True,
        ))

    def list_repair_task_events_for_project(self, project_id: str) -> tuple[RepairTaskEvent, ...]:
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must not be empty")
        task_ids = {item.task_id for item in self.list_repair_tasks(project_id)}
        return tuple(sorted(
            (item for item in self._list("repair-task-events") if item.task_id in task_ids),
            key=lambda item: (item.task_id, item.sequence),
        ))

    def list_fix_commits_for_project(self, project_id: str) -> tuple[FixCommitRecord, ...]:
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must not be empty")
        return tuple(sorted(
            (item for item in self._list("fix-commits") if item.project_id == project_id),
            key=lambda item: (item.linked_at, item.fix_id),
        ))

    def list_repair_verifications_for_project(self, project_id: str) -> tuple[RepairVerificationRecord, ...]:
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must not be empty")
        return tuple(sorted(
            (item for item in self._list("repair-verifications") if item.project_id == project_id),
            key=lambda item: (item.recorded_at, item.verification_id),
        ))

    def append_repair_task_event(self, record: RepairTaskEvent, *, expected_sequence: int) -> Path:
        if not isinstance(record, RepairTaskEvent):
            raise TypeError("repair-task-events requires RepairTaskEvent")
        task = self.load_repair_task(record.task_id)
        with self._lock(self._path("repair-tasks", record.task_id)):
            events = self.list_repair_task_events(record.task_id)
            current = events[-1] if events else None
            sequence = current.sequence if current else 0
            if sequence != expected_sequence or record.sequence != sequence + 1:
                raise VerificationRecordConflictError("repair task workflow version does not match expected sequence")
            if current is None:
                if record.event_type != "created" or (record.status, record.assignee, record.progress_percent) != ("open", None, 0):
                    raise ValueError("first repair task event must initialize an open unassigned workflow")
            else:
                if record.event_type in {"blocked", "changes_requested"} and not record.note.strip():
                    raise ValueError("blocked and change-request events require a non-empty note")
                transitions = {
                    ("open", "claimed"): "claimed",
                    ("claimed", "started"): "in_progress",
                    ("in_progress", "progress_updated"): "in_progress",
                    ("claimed", "blocked"): "blocked",
                    ("in_progress", "blocked"): "blocked",
                    ("blocked", "resumed"): "in_progress",
                    ("in_progress", "submitted_for_review"): "in_review",
                    ("in_review", "changes_requested"): "in_progress",
                    ("in_review", "verified"): "verified",
                }
                if transitions.get((current.status, record.event_type)) != record.status:
                    raise ValueError("invalid repair task workflow transition")
                if record.event_type == "claimed":
                    if record.assignee != record.actor or current.assignee is not None:
                        raise ValueError("claim must assign the task to its claiming actor")
                elif record.event_type in {"started", "progress_updated", "blocked", "resumed", "submitted_for_review"}:
                    if record.actor != current.assignee or record.assignee != current.assignee:
                        raise ValueError("only the assigned owner may perform this workflow action")
                elif record.assignee != current.assignee:
                    raise ValueError("workflow transition cannot silently change task assignee")
                if record.progress_percent < current.progress_percent:
                    raise ValueError("repair task progress cannot move backwards")
                if record.event_type == "progress_updated" and record.progress_percent == current.progress_percent:
                    raise ValueError("progress update must change the percentage")
                if record.event_type == "submitted_for_review":
                    if record.progress_percent != 100 or not record.fix_id:
                        raise ValueError("review submission requires 100% progress and a linked fix commit")
                    fix = self.load_fix_commit(record.fix_id)
                    if fix.task_id != task.task_id:
                        raise ValueError("review fix commit must belong to this repair task")
                elif record.fix_id != current.fix_id and record.event_type not in {"verified", "submitted_for_review"}:
                    raise ValueError("fix commit can only be selected when submitting for review")
                if record.event_type == "verified":
                    if not record.verification_id or record.fix_id != current.fix_id:
                        raise ValueError("verification must reference the reviewed fix commit")
                    verification = self.load_repair_verification(record.verification_id)
                    if verification.task_id != task.task_id or verification.fix_id != record.fix_id or not verification.passed:
                        raise ValueError("task can only be verified by a passed regression for its reviewed fix")
                elif record.verification_id != current.verification_id:
                    raise ValueError("verification can only be selected when verifying the task")
            return self._save("repair-task-events", record)

    def list_repair_task_events(self, task_id: str) -> tuple[RepairTaskEvent, ...]:
        return tuple(sorted(
            (item for item in self._list("repair-task-events") if item.task_id == task_id),
            key=lambda item: item.sequence,
        ))

    def save_fix_commit(self, record: FixCommitRecord) -> Path:
        if not isinstance(record, FixCommitRecord):
            raise TypeError("fix-commits requires FixCommitRecord")
        # Serialize duplicate-commit detection per task, even with distinct fix IDs.
        task_path = self._path("repair-tasks", record.task_id)
        with self._lock(task_path):
            task = self.load_repair_task(record.task_id)
            if (task.finding_id, task.project_id, task.revision) != (
                record.finding_id, record.project_id, record.source_revision
            ):
                raise ValueError("fix commit provenance must match its repair task")
            if record.fix_revision == record.source_revision:
                raise ValueError("fix revision must differ from the source revision")
            if any(item.commit_sha == record.commit_sha for item in self.list_fix_commits(record.task_id)):
                raise VerificationRecordConflictError("commit is already linked to this repair task")
            return self._save("fix-commits", record)

    def load_fix_commit(self, fix_id: str) -> FixCommitRecord:
        return self._load("fix-commits", fix_id)

    def list_fix_commits(self, task_id: str) -> tuple[FixCommitRecord, ...]:
        return tuple(sorted(
            (item for item in self._list("fix-commits") if item.task_id == task_id),
            key=lambda item: (item.linked_at, item.fix_id), reverse=True,
        ))

    def save_repair_verification(self, record: RepairVerificationRecord) -> Path:
        if not isinstance(record, RepairVerificationRecord):
            raise TypeError("repair-verifications requires RepairVerificationRecord")
        fix = self.load_fix_commit(record.fix_id)
        if (fix.task_id, fix.finding_id, fix.project_id, fix.source_revision, fix.fix_revision) != (
            record.task_id, record.finding_id, record.project_id, record.source_revision, record.fix_revision
        ):
            raise ValueError("repair verification provenance must match its fix commit")
        run = self.load_run(record.run_id)
        if run.project_id != record.project_id or run.revision != record.fix_revision:
            raise ValueError("regression run must target the fix project and revision")
        evaluation = self.load_gate_evaluation(record.evaluation_id)
        if (
            evaluation.run_id != record.run_id
            or evaluation.project_id != record.project_id
            or evaluation.revision != record.fix_revision
            or evaluation.decision != record.decision
        ):
            raise ValueError("quality-gate evaluation must match the regression run and recorded decision")
        return self._save("repair-verifications", record)

    def load_repair_verification(self, verification_id: str) -> RepairVerificationRecord:
        return self._load("repair-verifications", verification_id)

    def list_repair_verifications(self, fix_id: str) -> tuple[RepairVerificationRecord, ...]:
        return tuple(sorted(
            (item for item in self._list("repair-verifications") if item.fix_id == fix_id),
            key=lambda item: (item.recorded_at, item.verification_id), reverse=True,
        ))

    def append_finding_event(self, record: FindingEvent, *, expected_sequence: int) -> Path:
        if not isinstance(record, FindingEvent):
            raise TypeError("finding-events requires FindingEvent")
        lock_dir = self.root / ".finding-locks"
        lock_dir.mkdir(parents=True, exist_ok=True)
        lock_path = lock_dir / f"{record.finding_id}.json"
        with self._lock(lock_path):
            events = self.list_finding_events(record.finding_id)
            current_sequence = events[-1].sequence if events else 0
            if current_sequence != expected_sequence or record.sequence != current_sequence + 1:
                raise VerificationRecordConflictError("finding version does not match expected sequence")
            if not events:
                if record.event_type != "created":
                    raise ValueError("first finding event must be created")
            else:
                previous = events[-1]
                if record.event_type == "created":
                    raise VerificationRecordConflictError("finding already exists")
                if (record.project_id, record.revision, record.run_id, record.case_id) != (
                    previous.project_id, previous.revision, previous.run_id, previous.case_id
                ):
                    raise ValueError("finding project/revision/run/case identity is immutable")
                transitions = {
                    ("open", "acknowledged"): "acknowledged",
                    ("open", "resolved"): "resolved",
                    ("acknowledged", "resolved"): "resolved",
                    ("resolved", "open"): "reopened",
                }
                expected_event = transitions.get((previous.status, record.status))
                if record.event_type == "updated":
                    if record.status != previous.status:
                        raise ValueError("updated event cannot change finding status")
                elif expected_event != record.event_type:
                    raise ValueError("invalid finding lifecycle transition")
            return self._save("finding-events", record)

    def list_finding_events_for_project(self, project_id: str) -> tuple[FindingEvent, ...]:
        return tuple(item for item in self._list("finding-events") if item.project_id == project_id)

    def list_finding_events(self, finding_id: str) -> tuple[FindingEvent, ...]:
        return tuple(sorted(
            (item for item in self._list("finding-events") if item.finding_id == finding_id),
            key=lambda item: item.sequence,
        ))

    def save_artifact(self, record: ArtifactRecord) -> Path:
        self.load_run(record.run_id)
        if record.execution_id is not None:
            execution = self.load_execution(record.execution_id)
            if execution.run_id != record.run_id:
                raise ValueError("artifact execution belongs to a different run")
        return self._save("artifacts", record)

    def recover_active_run(self, run_id: str, *, actor: str, reason: str,
                           expected_updated_at: datetime, recovery_event_id: str,
                           recovery_operation_id: str, task_id: str) -> VerificationRun:
        """Close an active Run through a locked, auditable recovery-only transition."""
        from dataclasses import replace
        from datetime import timezone

        for value, name in ((run_id, "run_id"), (recovery_event_id, "recovery_event_id"),
                            (recovery_operation_id, "recovery_operation_id"), (task_id, "task_id")):
            if not isinstance(value, str) or not _ID.fullmatch(value) or value in {".", ".."}:
                raise ValueError(f"{name} must be a safe identifier")
        if not isinstance(actor, str) or not actor.strip() or not isinstance(reason, str) or not reason.strip():
            raise ValueError("recovery actor and reason must be non-empty")
        if len(reason) > 1000:
            raise ValueError("recovery reason is too long")
        if not isinstance(expected_updated_at, datetime) or expected_updated_at.tzinfo is None:
            raise ValueError("expected_updated_at must be timezone-aware")

        lock_dir = self.root / ".recovery-locks"
        if lock_dir.is_symlink():
            raise ValueError("recovery lock directory must not be a symlink")
        lock_dir.mkdir(parents=True, exist_ok=True)
        if lock_dir.is_symlink():
            raise ValueError("recovery lock directory must not be a symlink")
        with self._lock(lock_dir / f"{run_id}.lock"):
            run = self.load_run(run_id)
            if run.recovery_event_id == recovery_event_id and run.recovery_operation_id == recovery_operation_id:
                event = self.load_recovery_event(recovery_event_id)
                self._validate_recovery_event(
                    event, event_id=recovery_event_id, run_id=run_id, task_id=task_id,
                    recovery_operation_id=recovery_operation_id, actor=actor,
                    reason=reason, expected_updated_at=expected_updated_at,
                )
                if event["status"] == "prepared":
                    committed = dict(event, resulting_updated_at=run.updated_at.isoformat(), status="committed")
                    self._write_recovery_event(self._recovery_event_path(recovery_event_id), committed)
                elif event["status"] != "committed":
                    raise VerificationRecordConflictError("recovery event has an unsupported state")
                return run

            if run.status not in {"queued", "running"}:
                raise VerificationRecordConflictError("only queued or running Runs may be recovery-closed")
            if run.updated_at != expected_updated_at:
                raise VerificationRecordConflictError("Run updated_at does not match recovery expectation")
            if run.recovery_event_id is not None or run.recovery_operation_id is not None:
                raise VerificationRecordConflictError("Run already contains recovery markers")

            event_path = self._recovery_event_path(recovery_event_id)
            event_path.parent.mkdir(parents=True, exist_ok=True)
            if event_path.parent.is_symlink() or event_path.is_symlink():
                raise ValueError("recovery event path must not contain symlinks")
            # Validate every timestamp/model invariant before publishing a prepared
            # event. A wall-clock rollback must not strand an unusable event.
            now = datetime.now(timezone.utc)
            if run.started_at is not None:
                now = max(now, run.started_at + timedelta(microseconds=1))
            now = max(now, run.updated_at + timedelta(microseconds=1))
            closed = replace(
                run, status="error", finished_at=now, updated_at=now,
                diagnostics=run.diagnostics + (f"Recovered by {actor}: {reason}",),
                recovery_event_id=recovery_event_id,
                recovery_operation_id=recovery_operation_id,
            )
            event = {
                "schema_version": 1, "event_id": recovery_event_id,
                "run_id": run_id, "task_id": task_id,
                "recovery_operation_id": recovery_operation_id,
                "actor": actor, "reason": reason,
                "prior_status": run.status, "new_status": "error",
                "expected_updated_at": expected_updated_at.isoformat(),
                "created_at": datetime.now(timezone.utc).isoformat(),
                "status": "prepared",
            }
            with self._lock(event_path):
                if event_path.exists():
                    existing = json.loads(event_path.read_text(encoding="utf-8"))
                    self._validate_recovery_event(
                        existing, event_id=recovery_event_id, run_id=run_id, task_id=task_id,
                        recovery_operation_id=recovery_operation_id, actor=actor,
                        reason=reason, expected_updated_at=expected_updated_at,
                        prior_status=run.status,
                    )
                    if existing.get("status") != "prepared":
                        raise VerificationRecordConflictError("recovery event already exists in a non-retryable state")
                    event = existing
                else:
                    self._write_recovery_event(event_path, event)
    
                self._save_recovered_run(closed, expected_updated_at=run.updated_at)
                committed = dict(event, resulting_updated_at=closed.updated_at.isoformat(), status="committed")
                self._write_recovery_event(event_path, committed)
                return closed

    def _recovery_event_path(self, recovery_event_id: str) -> Path:
        if (not isinstance(recovery_event_id, str) or not _ID.fullmatch(recovery_event_id)
                or recovery_event_id in {".", ".."}):
            raise ValueError("invalid recovery event ID")
        directory = self.root / "recovery-events"
        if directory.is_symlink():
            raise ValueError("recovery event directory must not be a symlink")
        return directory / f"{recovery_event_id}.json"

    @staticmethod
    def _validate_recovery_event(event: dict, *, event_id: str, run_id: str, task_id: str,
                                 recovery_operation_id: str, actor: str, reason: str,
                                 expected_updated_at: datetime, prior_status: str | None = None) -> None:
        expected = {
            "schema_version": 1, "event_id": event_id, "run_id": run_id, "task_id": task_id,
            "recovery_operation_id": recovery_operation_id, "actor": actor,
            "reason": reason, "new_status": "error",
            "expected_updated_at": expected_updated_at.isoformat(),
        }
        if prior_status is not None:
            expected["prior_status"] = prior_status
        if any(event.get(key) != value for key, value in expected.items()):
            raise VerificationRecordConflictError("recovery event does not match the requested operation")
        if event.get("event_id") is None or not isinstance(event.get("event_id"), str):
            raise VerificationRecordConflictError("recovery event identity is missing")
        if event.get("status") not in {"prepared", "committed"}:
            raise VerificationRecordConflictError("recovery event state is invalid")

    def load_recovery_event(self, recovery_event_id: str) -> dict:
        path = self._recovery_event_path(recovery_event_id)
        if path.is_symlink() or not path.is_file():
            raise VerificationRecordNotFoundError("recovery event was not found")
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or value.get("event_id") != recovery_event_id:
            raise ValueError("recovery event identity mismatch")
        return value

    @staticmethod
    def _write_recovery_event(path: Path, value: dict) -> None:
        if path.parent.is_symlink() or path.is_symlink():
            raise ValueError("recovery event path must not contain symlinks")
        fd, temporary = tempfile.mkstemp(prefix=".recovery-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
            if os.name != "nt":
                dir_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
        except Exception:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
            raise

    def load_run(self, record_id: str) -> VerificationRun:
        return self._load("runs", record_id)

    def load_execution(self, record_id: str) -> ExecutionRecord:
        return self._load("executions", record_id)

    def load_case_result(self, record_id: str) -> TestCaseResult:
        return self._load("case-results", record_id)

    def load_report(self, record_id: str) -> TestReport:
        return self._load("reports", record_id)

    def load_artifact(self, record_id: str) -> ArtifactRecord:
        return self._load("artifacts", record_id)

    def list_runs(self, project_id: str) -> tuple[VerificationRun, ...]:
        return tuple(item for item in self._list("runs") if item.project_id == project_id)

    def list_plan_runs(self, project_id: str, plan_id: str) -> tuple[VerificationRun, ...]:
        """Return attempts linked to one plan, scoped to the owning project."""
        return tuple(sorted(
            (item for item in self._list("runs")
             if item.project_id == project_id and item.plan_id == plan_id),
            key=lambda item: (item.attempt_number or 0, item.created_at, item.run_id),
        ))

    def list_executions(self, run_id: str) -> tuple[ExecutionRecord, ...]:
        return tuple(item for item in self._list("executions") if item.run_id == run_id)

    def list_case_results(self, run_id: str) -> tuple[TestCaseResult, ...]:
        return tuple(item for item in self._list("case-results") if item.run_id == run_id)

    def list_reports(self, run_id: str) -> tuple[TestReport, ...]:
        return tuple(item for item in self._list("reports") if item.run_id == run_id)

    def list_artifacts(self, run_id: str) -> tuple[ArtifactRecord, ...]:
        return tuple(item for item in self._list("artifacts") if item.run_id == run_id)

    def _path(self, collection: str, record_id: str) -> Path:
        if collection not in _TYPES or not isinstance(record_id, str) or not _ID.fullmatch(record_id) or record_id in {".", ".."}:
            raise ValueError("invalid collection or record identifier")
        base = (self.root / collection).resolve()
        root = self.root.resolve()
        if base.parent != root:
            raise ValueError("record directory escapes repository root")
        path = (base / f"{record_id}.json").resolve()
        if path.parent != base:
            raise ValueError("record path escapes repository directory")
        return path

    @contextmanager
    def _lock(self, path: Path):
        lock_path = path.with_name(f".{path.name}.lock")
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        fd = os.open(lock_path, flags, 0o600)
        locked = False
        try:
            if os.name == "nt":
                import msvcrt
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"\0")
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX)
            locked = True
            yield
        finally:
            if locked:
                if os.name == "nt":
                    import msvcrt
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def _save(self, collection: str, record, *, expected_updated_at=None, mutable=False,
              recovery_authorized: bool = False) -> Path:
        record_type, id_field = _TYPES[collection]
        if not isinstance(record, record_type):
            raise TypeError(f"{collection} requires {record_type.__name__}")
        record_id = getattr(record, id_field)
        path = self._path(collection, record_id)
        if collection == "runs" and not recovery_authorized and (
            record.recovery_event_id is not None or record.recovery_operation_id is not None
        ):
            raise VerificationRecordConflictError("recovery markers may only be written by recover_active_run")
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock(path):
            if path.exists():
                if not mutable or expected_updated_at is None:
                    raise VerificationRecordConflictError("record already exists; immutable records cannot be overwritten")
                current = self._read_payload(path, record_type)
                current_updated = current.updated_at
                if current_updated != expected_updated_at:
                    raise VerificationRecordConflictError("record updated_at does not match expected value")
                if record.updated_at <= current_updated:
                    raise VerificationRecordConflictError("updated_at must be strictly later than current value")
                if current.status in {"completed", "failed", "timed_out", "cancelled", "error"}:
                    raise VerificationRecordConflictError("terminal verification runs are immutable")
                allowed = {"queued": {"running"}, "running": {"completed", "failed", "timed_out", "cancelled", "error"}}
                recovery_close = (
                    current.status == "queued" and record.status == "error"
                    and record.recovery_event_id is not None
                    and record.recovery_operation_id is not None
                    and record.started_at is None and record.finished_at is not None
                )
                if record.status not in allowed.get(current.status, set()) and not recovery_close:
                    raise VerificationRecordConflictError("invalid verification run state transition")
                if (
                    current.project_id != record.project_id
                    or current.revision != record.revision
                    or current.case_ids != record.case_ids
                    or current.plan_id != record.plan_id
                    or current.diff_id != record.diff_id
                    or current.attempt_number != record.attempt_number
                    or current.triggered_by != record.triggered_by
                    or (
                        current.recovery_event_id != record.recovery_event_id
                        and not (recovery_authorized and current.recovery_event_id is None
                                 and record.recovery_event_id is not None)
                    )
                    or (
                        current.recovery_operation_id != record.recovery_operation_id
                        and not (recovery_authorized and current.recovery_operation_id is None
                                 and record.recovery_operation_id is not None)
                    )
                ):
                    raise VerificationRecordConflictError(
                        "run identity, revision, selected cases, and plan linkage are immutable"
                    )
            elif expected_updated_at is not None:
                raise VerificationRecordConflictError("cannot update a missing record")
            payload = {"format_version": VERIFICATION_FORMAT_VERSION, "record": record_to_dict(record)}
            fd, temporary = tempfile.mkstemp(prefix=f".{record_id}-", suffix=".tmp", dir=path.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    json.dump(payload, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
                    stream.write("\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, path)
            except Exception:
                try:
                    os.unlink(temporary)
                except FileNotFoundError:
                    pass
                raise
        return path

    def _read_payload(self, path: Path, record_type):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"corrupt verification record: {path.name}") from exc
        if not isinstance(payload, dict) or payload.get("format_version") != VERIFICATION_FORMAT_VERSION:
            raise ValueError("unsupported verification record format version")
        if not isinstance(payload.get("record"), dict):
            raise ValueError("verification record payload must be an object")
        try:
            return record_from_dict(record_type, payload["record"])
        except (TypeError, KeyError, ValueError) as exc:
            raise ValueError(f"invalid verification record: {path.name}") from exc

    def _load(self, collection: str, record_id: str):
        record_type, id_field = _TYPES[collection]
        path = self._path(collection, record_id)
        if not path.exists():
            raise VerificationRecordNotFoundError(str(path))
        record = self._read_payload(path, record_type)
        if getattr(record, id_field) != record_id:
            raise ValueError("stored record ID does not match requested ID")
        return record

    def _list(self, collection: str):
        record_type, id_field = _TYPES[collection]
        directory = self.root / collection
        if not directory.exists():
            return ()
        found = []
        for path in sorted(directory.glob("*.json")):
            record = self._load(collection, path.stem)
            found.append(record)
        return tuple(found)

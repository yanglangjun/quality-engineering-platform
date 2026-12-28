"""Evidence-backed, reviewable repair task drafts derived from findings."""
from __future__ import annotations

from hashlib import sha256

from .models import FixCommitRecord, RepairTaskEvent, RepairTaskRecord, RepairTaskWorkflowRecord, RepairVerificationRecord
from .repository import JsonVerificationRepository, VerificationRecordConflictError


class RepairTaskService:
    """Create immutable repair task drafts; hypotheses never replace confirmed facts."""

    def __init__(self, repository: JsonVerificationRepository):
        self._records = repository

    def create_from_finding(
        self, task_id: str, finding_id: str, *, actor: str,
        confirmed_facts: tuple[str, ...],
        acceptance_criteria: tuple[str, ...],
        code_location_clues: tuple[str, ...] = (),
        root_cause_hypotheses: tuple[str, ...] = (),
        hypothesis_confidence: float | None = None,
        fix_suggestions: tuple[str, ...] = (),
        expected_finding_version: int | None = None,
    ) -> RepairTaskRecord:
        events = self._records.list_finding_events(finding_id)
        if not events:
            from .repository import VerificationRecordNotFoundError
            raise VerificationRecordNotFoundError(finding_id)
        finding = events[-1]
        if expected_finding_version is not None and finding.sequence != expected_finding_version:
            raise VerificationRecordConflictError("finding version does not match expected version")
        record = RepairTaskRecord(
            task_id=task_id, finding_id=finding.finding_id,
            finding_version=finding.sequence, project_id=finding.project_id,
            revision=finding.revision, run_id=finding.run_id, case_id=finding.case_id,
            title=finding.title, description=finding.description, severity=finding.severity,
            evidence_artifact_ids=finding.evidence_artifact_ids,
            confirmed_facts=confirmed_facts, code_location_clues=code_location_clues,
            root_cause_hypotheses=root_cause_hypotheses,
            hypothesis_confidence=hypothesis_confidence,
            fix_suggestions=fix_suggestions, acceptance_criteria=acceptance_criteria,
            created_by=actor,
        )
        self._records.save_repair_task(record)
        self._append_workflow_event(record.task_id, "created", actor, note="Repair task created")
        return record

    def _workflow(self, task_id: str) -> RepairTaskWorkflowRecord:
        task = self._records.load_repair_task(task_id)
        events = self._records.list_repair_task_events(task_id)
        if not events:
            raise ValueError("repair task workflow has not been initialized")
        first, last = events[0], events[-1]
        return RepairTaskWorkflowRecord(
            task_id=task_id, project_id=task.project_id, status=last.status,
            assignee=last.assignee, progress_percent=last.progress_percent,
            version=last.sequence, fix_id=last.fix_id,
            verification_id=last.verification_id, created_at=first.occurred_at,
            updated_at=last.occurred_at, updated_by=last.actor,
        )

    def workflow(self, task_id: str) -> RepairTaskWorkflowRecord:
        return self._workflow(task_id)

    def list_workflows(self, project_id: str) -> tuple[RepairTaskWorkflowRecord, ...]:
        return tuple(self._workflow(item.task_id) for item in self.list(project_id))

    def _append_workflow_event(self, task_id: str, event_type: str, actor: str, *,
        progress_percent: int | None = None, note: str = "", fix_id: str | None = None,
        verification_id: str | None = None) -> RepairTaskWorkflowRecord:
        self._records.load_repair_task(task_id)
        events = self._records.list_repair_task_events(task_id)
        previous = events[-1] if events else None
        defaults = {
            "created": ("open", None, 0), "claimed": ("claimed", actor, previous.progress_percent if previous else 0),
            "started": ("in_progress", previous.assignee if previous else None, previous.progress_percent if previous else 0),
            "progress_updated": ("in_progress", previous.assignee if previous else None, progress_percent),
            "blocked": ("blocked", previous.assignee if previous else None, previous.progress_percent if previous else 0),
            "resumed": ("in_progress", previous.assignee if previous else None, previous.progress_percent if previous else 0),
            "submitted_for_review": ("in_review", previous.assignee if previous else None, previous.progress_percent if previous else 0),
            "changes_requested": ("in_progress", previous.assignee if previous else None, previous.progress_percent if previous else 0),
            "verified": ("verified", previous.assignee if previous else None, previous.progress_percent if previous else 0),
        }
        if event_type not in defaults:
            raise ValueError("unsupported repair task workflow action")
        status, assignee, progress = defaults[event_type]
        seq = len(events) + 1
        event = RepairTaskEvent(
            event_id="rte-" + sha256(f"{task_id}:{seq}".encode()).hexdigest()[:24],
            task_id=task_id, sequence=seq, event_type=event_type, actor=actor,
            status=status, assignee=assignee,
            progress_percent=progress_percent if progress_percent is not None else progress,
            note=note, fix_id=fix_id if fix_id is not None else (previous.fix_id if previous else None),
            verification_id=verification_id if verification_id is not None else (previous.verification_id if previous else None),
        )
        self._records.append_repair_task_event(event, expected_sequence=seq - 1)
        return self._workflow(task_id)

    def claim(self, task_id: str, *, actor: str, note: str = "") -> RepairTaskWorkflowRecord:
        return self._append_workflow_event(task_id, "claimed", actor, note=note)

    def start(self, task_id: str, *, actor: str, note: str = "") -> RepairTaskWorkflowRecord:
        return self._append_workflow_event(task_id, "started", actor, note=note)

    def update_progress(self, task_id: str, *, actor: str, progress_percent: int, note: str = "") -> RepairTaskWorkflowRecord:
        return self._append_workflow_event(task_id, "progress_updated", actor, progress_percent=progress_percent, note=note)

    def block(self, task_id: str, *, actor: str, reason: str) -> RepairTaskWorkflowRecord:
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("blocking reason must not be empty")
        return self._append_workflow_event(task_id, "blocked", actor, note=reason)

    def resume(self, task_id: str, *, actor: str, note: str = "") -> RepairTaskWorkflowRecord:
        return self._append_workflow_event(task_id, "resumed", actor, note=note)

    def submit_for_review(self, task_id: str, *, actor: str, fix_id: str | None = None, note: str = "") -> RepairTaskWorkflowRecord:
        fixes = self.fix_commits(task_id)
        selected = fix_id or (fixes[0].fix_id if fixes else None)
        if selected is None:
            raise ValueError("review submission requires a linked fix commit")
        return self._append_workflow_event(task_id, "submitted_for_review", actor, fix_id=selected, note=note)

    def request_changes(self, task_id: str, *, actor: str, reason: str) -> RepairTaskWorkflowRecord:
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("change request reason must not be empty")
        return self._append_workflow_event(task_id, "changes_requested", actor, note=reason)

    def verify_work(self, task_id: str, *, actor: str, verification_id: str, note: str = "") -> RepairTaskWorkflowRecord:
        events = self._records.list_repair_task_events(task_id)
        if not events or not events[-1].fix_id:
            raise ValueError("task has no fix commit under review")
        return self._append_workflow_event(task_id, "verified", actor, fix_id=events[-1].fix_id, verification_id=verification_id, note=note)

    def link_fix_commit(
        self, task_id: str, fix_id: str, *, commit_sha: str, fix_revision: str,
        actor: str, description: str,
    ) -> FixCommitRecord:
        task = self._records.load_repair_task(task_id)
        record = FixCommitRecord(
            fix_id=fix_id, task_id=task.task_id, finding_id=task.finding_id,
            project_id=task.project_id, source_revision=task.revision,
            commit_sha=commit_sha, fix_revision=fix_revision,
            description=description, linked_by=actor,
        )
        self._records.save_fix_commit(record)
        return record

    def record_regression_verification(
        self, fix_id: str, verification_id: str, *, run_id: str,
        evaluation_id: str, actor: str, note: str = "",
    ) -> RepairVerificationRecord:
        fix = self._records.load_fix_commit(fix_id)
        evaluation = self._records.load_gate_evaluation(evaluation_id)
        record = RepairVerificationRecord(
            verification_id=verification_id, fix_id=fix.fix_id,
            task_id=fix.task_id, finding_id=fix.finding_id,
            project_id=fix.project_id, source_revision=fix.source_revision,
            fix_revision=fix.fix_revision, run_id=run_id,
            evaluation_id=evaluation_id, decision=evaluation.decision,
            recorded_by=actor, note=note,
        )
        # Repository repeats all cross-record checks before the immutable write.
        self._records.save_repair_verification(record)
        return record

    def fix_commits(self, task_id: str) -> tuple[FixCommitRecord, ...]:
        return self._records.list_fix_commits(task_id)

    def regression_verifications(self, fix_id: str) -> tuple[RepairVerificationRecord, ...]:
        return self._records.list_repair_verifications(fix_id)

    def get(self, task_id: str) -> RepairTaskRecord:
        return self._records.load_repair_task(task_id)

    def list(self, project_id: str) -> tuple[RepairTaskRecord, ...]:
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must not be empty")
        return self._records.list_repair_tasks(project_id)

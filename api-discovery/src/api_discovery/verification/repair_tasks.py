"""Evidence-backed, reviewable repair task drafts derived from findings."""
from __future__ import annotations

from .models import FixCommitRecord, RepairTaskRecord, RepairVerificationRecord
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
        return record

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
        run = self._records.load_run(run_id)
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

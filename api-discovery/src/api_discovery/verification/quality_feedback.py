"""Revision-level quality feedback across gates, findings, and repair outcomes."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .models import FindingEvent, RepairTaskEvent
from .quality_gate import QualityGatePolicy
from .quality_history import QualityHistoryService
from .repository import JsonVerificationRepository


@dataclass(frozen=True, slots=True)
class RevisionQualityFeedback:
    revision: str
    evaluation_id: str
    run_id: str
    evaluated_at: datetime
    decision: str
    pass_rate: float
    outcome_counts: tuple[tuple[str, int], ...]
    finding_count: int
    finding_status_counts: tuple[tuple[str, int], ...]
    finding_severity_counts: tuple[tuple[str, int], ...]
    finding_reopen_count: int
    repair_task_count: int
    repair_task_status_counts: tuple[tuple[str, int], ...]
    repair_verification_decision_counts: tuple[tuple[str, int], ...]
    verified_task_count: int


@dataclass(frozen=True, slots=True)
class QualityFeedbackTimeline:
    project_id: str
    policy: QualityGatePolicy
    revisions: tuple[RevisionQualityFeedback, ...]


class QualityFeedbackService:
    """Build a deterministic, read-only revision feedback timeline.

    Gate metrics use the latest evaluation per revision for the exact policy
    snapshot. Finding and repair metrics describe their latest persisted state,
    while recurrence and verification counts retain their append-only history.
    """

    def __init__(self, repository: JsonVerificationRepository):
        self._records = repository

    @staticmethod
    def _counts(values: dict[str, int]) -> tuple[tuple[str, int], ...]:
        return tuple(sorted(values.items()))

    @staticmethod
    def _latest_finding(events: tuple[FindingEvent, ...]) -> FindingEvent:
        ordered = tuple(sorted(events, key=lambda item: item.sequence))
        if not ordered or ordered[0].sequence != 1 or ordered[0].event_type != "created":
            raise ValueError("finding event history must begin with created sequence 1")
        if any(right.sequence != left.sequence + 1 for left, right in zip(ordered, ordered[1:])):
            raise ValueError("finding event sequence is incomplete")
        first = ordered[0]
        if any(
            item.project_id != first.project_id
            or item.revision != first.revision
            or item.run_id != first.run_id
            for item in ordered
        ):
            raise ValueError("finding event provenance changed within its history")
        return ordered[-1]

    @staticmethod
    def _latest_workflow(events: tuple[RepairTaskEvent, ...]) -> RepairTaskEvent:
        ordered = tuple(sorted(events, key=lambda item: item.sequence))
        if not ordered or ordered[0].sequence != 1 or ordered[0].event_type != "created":
            raise ValueError("repair workflow must begin with created sequence 1")
        if any(right.sequence != left.sequence + 1 for left, right in zip(ordered, ordered[1:])):
            raise ValueError("repair workflow sequence is incomplete")
        return ordered[-1]

    def timeline(
        self,
        project_id: str,
        *,
        policy: QualityGatePolicy | None = None,
        limit: int = 50,
    ) -> QualityFeedbackTimeline:
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must not be empty")
        policy = policy or QualityGatePolicy()
        if not isinstance(policy, QualityGatePolicy):
            raise TypeError("policy must be a QualityGatePolicy")
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("limit must be a positive integer")

        history = QualityHistoryService(self._records).history(
            project_id, policy=policy, limit=2_147_483_647,
        )
        latest_by_revision = {}
        for entry in history:
            current = latest_by_revision.get(entry.revision)
            if current is None or (entry.evaluated_at, entry.run_id) > (current.evaluated_at, current.run_id):
                latest_by_revision[entry.revision] = entry

        finding_events: dict[str, list[FindingEvent]] = {}
        for event in self._records.list_finding_events_for_project(project_id):
            finding_events.setdefault(event.finding_id, []).append(event)
        finding_latest: dict[str, FindingEvent] = {}
        finding_reopens: dict[str, int] = {}
        for finding_id, raw_events in finding_events.items():
            events = tuple(raw_events)
            latest = self._latest_finding(events)
            if latest.project_id != project_id:
                raise ValueError("finding project scope mismatch")
            finding_latest[finding_id] = latest
            finding_reopens[finding_id] = sum(item.event_type == "reopened" for item in events)

        tasks = self._records.list_repair_tasks(project_id)
        task_by_id = {item.task_id: item for item in tasks}
        workflow_events: dict[str, list[RepairTaskEvent]] = {task_id: [] for task_id in task_by_id}
        for event in self._records.list_repair_task_events_for_project(project_id):
            if event.task_id in workflow_events:
                workflow_events[event.task_id].append(event)

        workflow_latest = {}
        for task in tasks:
            events = tuple(workflow_events[task.task_id])
            latest = self._latest_workflow(events)
            source = finding_latest.get(task.finding_id)
            source_events = finding_events.get(task.finding_id, [])
            source_version = next((item for item in source_events if item.sequence == task.finding_version), None)
            if (
                source is None or source.project_id != project_id
                or source_version is None
                or (source_version.project_id, source_version.revision, source_version.run_id) !=
                   (task.project_id, task.revision, task.run_id)
            ):
                raise ValueError(f"repair task finding provenance is invalid: {task.task_id}")
            workflow_latest[task.task_id] = latest

        fixes = {item.fix_id: item for item in self._records.list_fix_commits_for_project(project_id)}
        verifications = self._records.list_repair_verifications_for_project(project_id)
        verification_counts: dict[str, dict[str, int]] = {}
        verification_by_id = {item.verification_id: item for item in verifications}
        for task in tasks:
            latest = workflow_latest[task.task_id]
            if latest.fix_id:
                fix = fixes.get(latest.fix_id)
                if (
                    fix is None or fix.task_id != task.task_id
                    or fix.finding_id != task.finding_id or fix.project_id != project_id
                    or fix.source_revision != task.revision
                ):
                    raise ValueError(f"repair workflow fix provenance is invalid: {task.task_id}")
            if latest.verification_id:
                verification = verification_by_id.get(latest.verification_id)
                if (
                    verification is None or verification.task_id != task.task_id
                    or verification.finding_id != task.finding_id
                    or verification.project_id != project_id
                    or verification.fix_id != latest.fix_id
                ):
                    raise ValueError(f"repair workflow verification provenance is invalid: {task.task_id}")
        for verification in verifications:
            task = task_by_id.get(verification.task_id)
            fix = fixes.get(verification.fix_id)
            if (
                task is None or fix is None
                or fix.task_id != task.task_id
                or fix.finding_id != task.finding_id
                or fix.project_id != project_id or fix.source_revision != task.revision
                or (verification.project_id, verification.source_revision) != (project_id, task.revision)
                or (verification.fix_id, verification.task_id, verification.finding_id) !=
                   (fix.fix_id, task.task_id, task.finding_id)
                or verification.fix_revision != fix.fix_revision
            ):
                raise ValueError(f"repair verification provenance is invalid: {verification.verification_id}")
            run = self._records.load_run(verification.run_id)
            evaluation = self._records.load_gate_evaluation(verification.evaluation_id)
            if (
                run.project_id != project_id or run.revision != verification.fix_revision
                or evaluation.run_id != run.run_id
                or evaluation.project_id != project_id
                or evaluation.revision != verification.fix_revision
                or evaluation.decision != verification.decision
            ):
                raise ValueError(f"repair verification evidence provenance is invalid: {verification.verification_id}")
            bucket = verification_counts.setdefault(task.revision, {})
            bucket[verification.decision] = bucket.get(verification.decision, 0) + 1

        revision_buckets: dict[str, dict[str, object]] = {}
        for revision, entry in latest_by_revision.items():
            revision_buckets[revision] = {
                "entry": entry, "findings": [], "tasks": [], "verification_counts": {},
                "reopens": 0, "verified": 0,
            }
        for finding_id, latest in finding_latest.items():
            bucket = revision_buckets.setdefault(latest.revision, {
                "entry": None, "findings": [], "tasks": [], "verification_counts": {},
                "reopens": 0, "verified": 0,
            })
            bucket["findings"].append(latest)
            bucket["reopens"] += finding_reopens[finding_id]
        for task in tasks:
            bucket = revision_buckets.setdefault(task.revision, {
                "entry": None, "findings": [], "tasks": [], "verification_counts": {},
                "reopens": 0, "verified": 0,
            })
            latest = workflow_latest[task.task_id]
            bucket["tasks"].append(latest)
            if latest.status == "verified":
                verification = verification_by_id.get(latest.verification_id)
                if verification is None or not verification.passed:
                    raise ValueError(f"verified workflow lacks passed evidence: {task.task_id}")
                bucket["verified"] += 1
        for revision, counts in verification_counts.items():
            bucket = revision_buckets.setdefault(revision, {
                "entry": None, "findings": [], "tasks": [], "verification_counts": {},
                "reopens": 0, "verified": 0,
            })
            bucket["verification_counts"] = counts

        feedback = []
        for revision, bucket in revision_buckets.items():
            entry = bucket["entry"]
            if entry is None:
                # Revisions without a quality-gate evaluation are operational context,
                # not a quality trend point; keep them out of the timeline.
                continue
            findings = bucket["findings"]
            tasks_for_revision = bucket["tasks"]
            status_counts: dict[str, int] = {}
            severity_counts: dict[str, int] = {}
            task_status_counts: dict[str, int] = {}
            for finding in findings:
                status_counts[finding.status] = status_counts.get(finding.status, 0) + 1
                severity_counts[finding.severity] = severity_counts.get(finding.severity, 0) + 1
            for workflow in tasks_for_revision:
                task_status_counts[workflow.status] = task_status_counts.get(workflow.status, 0) + 1
            feedback.append(RevisionQualityFeedback(
                revision=revision, evaluation_id=entry.evaluation_id, run_id=entry.run_id,
                evaluated_at=entry.evaluated_at, decision=entry.decision, pass_rate=entry.pass_rate,
                outcome_counts=entry.counts, finding_count=len(findings),
                finding_status_counts=self._counts(status_counts),
                finding_severity_counts=self._counts(severity_counts),
                finding_reopen_count=bucket["reopens"],
                repair_task_count=len(tasks_for_revision),
                repair_task_status_counts=self._counts(task_status_counts),
                repair_verification_decision_counts=self._counts(bucket["verification_counts"]),
                verified_task_count=bucket["verified"],
            ))
        feedback.sort(key=lambda item: (item.evaluated_at, item.revision), reverse=True)
        return QualityFeedbackTimeline(
            project_id=project_id, policy=policy, revisions=tuple(feedback[:limit]),
        )

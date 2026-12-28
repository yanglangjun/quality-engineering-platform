"""Read-only repair operations and quality feedback derived from immutable records."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .models import FindingEvent, RepairTaskEvent
from .repository import JsonVerificationRepository


@dataclass(frozen=True, slots=True)
class RepairTaskOperationalEntry:
    task_id: str
    finding_id: str
    title: str
    severity: str
    status: str
    assignee: str | None
    progress_percent: int
    workflow_version: int
    fix_id: str | None
    created_at: datetime
    updated_at: datetime
    age_seconds: float
    lead_time_seconds: float | None
    active_cycle_seconds: float
    blocked_seconds: float
    review_seconds: float
    stale: bool
    verification_decision: str | None
    finding_reopen_count: int


@dataclass(frozen=True, slots=True)
class RepairOperationsSummary:
    project_id: str
    as_of: datetime
    stale_after_seconds: float
    total_tasks: int
    status_counts: tuple[tuple[str, int], ...]
    assignee_counts: tuple[tuple[str, int], ...]
    severity_counts: tuple[tuple[str, int], ...]
    verification_decision_counts: tuple[tuple[str, int], ...]
    stale_task_ids: tuple[str, ...]
    blocked_task_ids: tuple[str, ...]
    verified_count: int
    average_verified_lead_time_seconds: float | None
    total_active_cycle_seconds: float
    total_blocked_seconds: float
    total_review_seconds: float
    tasks: tuple[RepairTaskOperationalEntry, ...]


class RepairOperationsService:
    """Build deterministic, read-only repair metrics from persisted source records.

    Durations are wall-clock seconds between event timestamps:
    - age: task creation to caller-supplied as_of for every task;
    - lead time: task creation to its verified event, only for verified tasks;
    - active/blocked/review: sum of intervals whose preceding event projects
      the workflow into in_progress/blocked/in_review respectively.
    An open interval is measured through as_of. No due dates are inferred.
    """

    def __init__(self, repository: JsonVerificationRepository):
        self._records = repository

    @staticmethod
    def _validate(project_id: str, as_of: datetime, stale_after: timedelta) -> None:
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must not be empty")
        if not isinstance(as_of, datetime) or as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError("as_of must be timezone-aware")
        if not isinstance(stale_after, timedelta) or stale_after <= timedelta(0):
            raise ValueError("stale_after must be a positive timedelta")

    @staticmethod
    def _durations(events: tuple[RepairTaskEvent, ...], as_of: datetime) -> tuple[float, float, float, float]:
        if not events:
            raise ValueError("repair task workflow has no events")
        if as_of < events[-1].occurred_at:
            raise ValueError("as_of cannot precede the latest workflow event")
        active = blocked = review = 0.0
        for index, event in enumerate(events):
            end = events[index + 1].occurred_at if index + 1 < len(events) else as_of
            if end < event.occurred_at:
                raise ValueError("workflow event timestamps must be monotonic")
            seconds = (end - event.occurred_at).total_seconds()
            if event.status == "in_progress":
                active += seconds
            elif event.status == "blocked":
                blocked += seconds
            elif event.status == "in_review":
                review += seconds
        age = (as_of - events[0].occurred_at).total_seconds()
        lead = (events[-1].occurred_at - events[0].occurred_at).total_seconds() if events[-1].status == "verified" else None
        return age, lead, active, blocked, review

    def summary(
        self,
        project_id: str,
        *,
        as_of: datetime,
        stale_after: timedelta = timedelta(days=7),
    ) -> RepairOperationsSummary:
        self._validate(project_id, as_of, stale_after)
        tasks = self._records.list_repair_tasks(project_id)
        task_by_id = {item.task_id: item for item in tasks}
        events_by_task: dict[str, list[RepairTaskEvent]] = {task_id: [] for task_id in task_by_id}
        for event in self._records.list_repair_task_events_for_project(project_id):
            events_by_task[event.task_id].append(event)
        findings: dict[str, list[FindingEvent]] = {}
        for event in self._records.list_finding_events_for_project(project_id):
            findings.setdefault(event.finding_id, []).append(event)
        fixes = {
            item.fix_id: item
            for item in self._records.list_fix_commits_for_project(project_id)
        }
        verifications = {
            item.verification_id: item
            for item in self._records.list_repair_verifications_for_project(project_id)
        }

        entries: list[RepairTaskOperationalEntry] = []
        for task in tasks:
            events = tuple(sorted(events_by_task[task.task_id], key=lambda item: item.sequence))
            if not events:
                raise ValueError(f"repair task workflow is missing: {task.task_id}")
            if task.project_id != project_id:
                raise ValueError("repair task project scope mismatch")
            age, lead, active, blocked, review = self._durations(events, as_of)
            first, last = events[0], events[-1]
            if first.event_type != "created" or first.sequence != 1:
                raise ValueError(f"repair task workflow is invalid: {task.task_id}")
            if any(right.sequence != left.sequence + 1 for left, right in zip(events, events[1:])):
                raise ValueError(f"repair task workflow sequence is incomplete: {task.task_id}")
            source_finding_events = findings.get(task.finding_id, ())
            if not source_finding_events:
                raise ValueError(f"source finding is missing from project: {task.finding_id}")
            latest_finding = max(source_finding_events, key=lambda item: item.sequence)
            if latest_finding.project_id != project_id:
                raise ValueError("source finding project scope mismatch")
            fix = fixes.get(last.fix_id) if last.fix_id else None
            if last.fix_id and (fix is None or fix.task_id != task.task_id):
                raise ValueError(f"workflow fix provenance is invalid: {task.task_id}")
            verification = verifications.get(last.verification_id) if last.verification_id else None
            if last.verification_id:
                if (
                    verification is None or verification.task_id != task.task_id
                    or verification.fix_id != last.fix_id or verification.project_id != project_id
                ):
                    raise ValueError(f"workflow verification provenance is invalid: {task.task_id}")
            if last.status == "verified" and (verification is None or not verification.passed):
                raise ValueError(f"verified workflow lacks passed regression evidence: {task.task_id}")
            recurrence = sum(1 for item in source_finding_events if item.event_type == "reopened")
            stale = as_of - last.occurred_at >= stale_after
            entries.append(RepairTaskOperationalEntry(
                task_id=task.task_id, finding_id=task.finding_id, title=task.title,
                severity=latest_finding.severity, status=last.status, assignee=last.assignee,
                progress_percent=last.progress_percent, workflow_version=last.sequence,
                fix_id=last.fix_id, created_at=first.occurred_at, updated_at=last.occurred_at,
                age_seconds=age, lead_time_seconds=lead, active_cycle_seconds=active,
                blocked_seconds=blocked, review_seconds=review, stale=stale,
                verification_decision=verification.decision if verification else None,
                finding_reopen_count=recurrence,
            ))
        entries.sort(key=lambda item: (item.updated_at, item.task_id), reverse=True)

        def counts(values):
            return tuple(sorted(values.items()))

        status_counts: dict[str, int] = {}
        assignee_counts: dict[str, int] = {}
        severity_counts: dict[str, int] = {}
        decision_counts: dict[str, int] = {}
        for item in entries:
            status_counts[item.status] = status_counts.get(item.status, 0) + 1
            assignee = item.assignee or "unassigned"
            assignee_counts[assignee] = assignee_counts.get(assignee, 0) + 1
            severity_counts[item.severity] = severity_counts.get(item.severity, 0) + 1
            if item.verification_decision:
                decision = item.verification_decision
                decision_counts[decision] = decision_counts.get(decision, 0) + 1
        completed = [item.lead_time_seconds for item in entries if item.lead_time_seconds is not None]
        return RepairOperationsSummary(
            project_id=project_id, as_of=as_of, stale_after_seconds=stale_after.total_seconds(),
            total_tasks=len(entries), status_counts=counts(status_counts),
            assignee_counts=counts(assignee_counts), severity_counts=counts(severity_counts),
            verification_decision_counts=counts(decision_counts),
            stale_task_ids=tuple(item.task_id for item in entries if item.stale),
            blocked_task_ids=tuple(item.task_id for item in entries if item.status == "blocked"),
            verified_count=len(completed),
            average_verified_lead_time_seconds=(sum(completed) / len(completed) if completed else None),
            total_active_cycle_seconds=sum(item.active_cycle_seconds for item in entries),
            total_blocked_seconds=sum(item.blocked_seconds for item in entries),
            total_review_seconds=sum(item.review_seconds for item in entries),
            tasks=tuple(entries),
        )

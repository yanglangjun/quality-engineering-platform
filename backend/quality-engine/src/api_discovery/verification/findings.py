
"""Append-only finding lifecycle and audit projection."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256

from .models import FindingEvent, FindingRecord
from .repository import JsonVerificationRepository, VerificationRecordNotFoundError


class FindingService:
    """Manage finding transitions through append-only, versioned audit events."""

    def __init__(self, repository: JsonVerificationRepository):
        self._records = repository

    @staticmethod
    def _record(events: tuple[FindingEvent, ...]) -> FindingRecord:
        if not events:
            raise VerificationRecordNotFoundError("finding does not exist")
        first, last = events[0], events[-1]
        return FindingRecord(
            finding_id=last.finding_id, project_id=last.project_id,
            revision=last.revision, run_id=last.run_id, case_id=last.case_id,
            title=last.title, description=last.description, severity=last.severity,
            status=last.status, evidence_artifact_ids=last.evidence_artifact_ids,
            resolution=last.resolution, version=last.sequence,
            created_at=first.occurred_at, updated_at=last.occurred_at,
            created_by=first.actor, updated_by=last.actor,
        )

    def get(self, finding_id: str) -> FindingRecord:
        return self._record(self._records.list_finding_events(finding_id))

    def events(self, finding_id: str) -> tuple[FindingEvent, ...]:
        events = self._records.list_finding_events(finding_id)
        if not events:
            raise VerificationRecordNotFoundError(finding_id)
        return events

    def list(self, project_id: str, *, status: str | None = None) -> tuple[FindingRecord, ...]:
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must not be empty")
        if status is not None and status not in {"open", "acknowledged", "resolved"}:
            raise ValueError("unsupported finding status")
        ids = sorted({
            item.finding_id for item in self._records.list_finding_events_for_project(project_id)
        })
        records = [self.get(finding_id) for finding_id in ids]
        if status is not None:
            records = [item for item in records if item.status == status]
        return tuple(sorted(records, key=lambda item: (item.updated_at, item.finding_id), reverse=True))

    def _append(
        self, finding_id: str, *, event_type: str, actor: str, note: str,
        status: str, resolution: str | None = None,
        title: str | None = None, description: str | None = None,
        severity: str | None = None, evidence_artifact_ids: tuple[str, ...] | None = None,
        expected_version: int | None = None,
    ) -> FindingRecord:
        events = self._records.list_finding_events(finding_id)
        if not events:
            raise VerificationRecordNotFoundError(finding_id)
        current = self._record(events)
        if expected_version is not None and current.version != expected_version:
            from .repository import VerificationRecordConflictError
            raise VerificationRecordConflictError("finding version does not match expected version")
        previous = events[-1]
        sequence = current.version + 1
        event_id = "fe-" + sha256(f"{finding_id}:{sequence}".encode()).hexdigest()[:24]
        event = FindingEvent(
            event_id=event_id, finding_id=finding_id, sequence=sequence,
            event_type=event_type, actor=actor, note=note,
            project_id=current.project_id, revision=current.revision,
            run_id=current.run_id, case_id=current.case_id,
            title=title or current.title, description=description or current.description,
            severity=severity or current.severity, status=status,
            evidence_artifact_ids=evidence_artifact_ids if evidence_artifact_ids is not None else current.evidence_artifact_ids,
            resolution=(resolution if resolution is not None else (current.resolution if status == "resolved" else None)),
            occurred_at=datetime.now().astimezone(),
        )
        self._records.append_finding_event(event, expected_sequence=current.version)
        return self.get(finding_id)

    def create(
        self, finding_id: str, *, project_id: str, revision: str, run_id: str,
        title: str, description: str, severity: str = "medium",
        case_id: str | None = None, evidence_artifact_ids: tuple[str, ...] = (),
        actor: str, note: str = "",
    ) -> FindingRecord:
        run = self._records.load_run(run_id)
        if run.project_id != project_id or run.revision != revision:
            raise ValueError("finding project/revision must match its run")
        if case_id is not None:
            results = [item for item in self._records.list_case_results(run_id) if item.case_id == case_id]
            if len(results) != 1:
                raise ValueError("finding case_id must identify exactly one persisted run result")
        for artifact_id in evidence_artifact_ids:
            artifact = self._records.load_artifact(artifact_id)
            if artifact.run_id != run_id:
                raise ValueError("finding evidence artifact must belong to its run")
        event = FindingEvent(
            event_id="fe-" + sha256(f"{finding_id}:1".encode()).hexdigest()[:24],
            finding_id=finding_id, sequence=1, event_type="created",
            actor=actor, note=note, project_id=project_id, revision=revision,
            run_id=run_id, case_id=case_id, title=title, description=description,
            severity=severity, status="open",
            evidence_artifact_ids=evidence_artifact_ids,
        )
        self._records.append_finding_event(event, expected_sequence=0)
        return self.get(finding_id)

    def acknowledge(self, finding_id: str, *, actor: str, note: str = "", expected_version: int | None = None) -> FindingRecord:
        return self._append(finding_id, event_type="acknowledged", actor=actor, note=note, status="acknowledged", expected_version=expected_version)

    def resolve(self, finding_id: str, *, actor: str, resolution: str, note: str = "", expected_version: int | None = None) -> FindingRecord:
        return self._append(finding_id, event_type="resolved", actor=actor, note=note, status="resolved", resolution=resolution, expected_version=expected_version)

    def reopen(self, finding_id: str, *, actor: str, note: str = "", expected_version: int | None = None) -> FindingRecord:
        return self._append(finding_id, event_type="reopened", actor=actor, note=note, status="open", expected_version=expected_version)

    def update_details(
        self, finding_id: str, *, actor: str, note: str = "",
        title: str | None = None, description: str | None = None,
        severity: str | None = None, evidence_artifact_ids: tuple[str, ...] | None = None,
        expected_version: int | None = None,
    ) -> FindingRecord:
        return self._append(
            finding_id, event_type="updated", actor=actor, note=note,
            status=self.get(finding_id).status, title=title, description=description,
            severity=severity, evidence_artifact_ids=evidence_artifact_ids,
            expected_version=expected_version,
        )

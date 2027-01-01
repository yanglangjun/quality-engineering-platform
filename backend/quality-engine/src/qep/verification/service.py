"""PostgreSQL application service for immutable verification tasks and outcomes."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from uuid import uuid4

from sqlalchemy import insert, select, update, func
from sqlalchemy.exc import IntegrityError

from qep.persistence.metadata import (
    human_decisions, requirement_versions, verification_dispatch_outbox,
    verification_evidence, verification_reports, verification_runs,
    verification_task_events, verification_tasks,
)


class VerificationTaskError(ValueError):
    pass


class VerificationTaskNotFoundError(VerificationTaskError):
    pass


class VerificationTaskConflictError(VerificationTaskError):
    pass


_VERDICTS = {"PASS", "FAIL", "BLOCKED", "INCONCLUSIVE", "NEEDS_HUMAN_REVIEW"}
_TASK_STATES = {"queued", "claimed", "prepared", "running", "completed", "failed", "blocked", "cancelled"}
_EXECUTION_STATES = {"running", "completed", "failed", "timed_out", "cancelled", "error"}
_DECISIONS = {"accepted", "rejected", "accepted_with_follow_up"}


def _canonical(value: dict) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _timestamp(value, name: str) -> datetime:
    if isinstance(value, datetime):
        result = value
    elif isinstance(value, str):
        try:
            result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise VerificationTaskError(f"{name} must be an ISO-8601 timestamp") from exc
    else:
        raise VerificationTaskError(f"{name} must be an ISO-8601 timestamp")
    if result.tzinfo is None or result.utcoffset() is None:
        raise VerificationTaskError(f"{name} must include a timezone")
    return result


class VerificationTaskService:
    def __init__(self, engine):
        self.engine = engine

    def create(self, task: dict) -> dict:
        required = {"schema_version", "task_id", "project_id", "created_at", "repository_url",
                    "base_commit_sha", "target_commit_sha", "requirement_snapshot", "code_change",
                    "status", "task_sha256"}
        if not isinstance(task, dict) or set(task) != required or task.get("schema_version") != 2 or task.get("status") != "queued":
            raise VerificationTaskError("verification task does not match schema version 2")
        unsigned = dict(task)
        supplied_digest = unsigned.pop("task_sha256")
        if sha256(_canonical(unsigned)).hexdigest() != supplied_digest:
            raise VerificationTaskError("task_sha256 does not match immutable task content")
        snapshot = task["requirement_snapshot"]
        with self.engine.begin() as connection:
            confirmed = connection.execute(select(requirement_versions.c.content_sha256).where(
                requirement_versions.c.project_id == task["project_id"],
                requirement_versions.c.requirement_id == snapshot["requirement_id"],
                requirement_versions.c.version == int(snapshot["version"]),
                requirement_versions.c.status == "confirmed",
            )).scalar_one_or_none()
            if confirmed != snapshot["content_sha256"]:
                raise VerificationTaskError("task requirement snapshot is not a confirmed QEP requirement version")
            try:
                connection.execute(insert(verification_tasks).values(
                    project_id=task["project_id"], task_id=task["task_id"],
                    requirement_id=snapshot["requirement_id"], requirement_version=int(snapshot["version"]),
                    repository_url=task["repository_url"], base_commit_sha=task["base_commit_sha"],
                    target_commit_sha=task["target_commit_sha"], requirement_snapshot=snapshot,
                    code_change=task["code_change"], task_sha256=supplied_digest,
                    task_status="queued", created_at=_timestamp(task["created_at"], "created_at"),
                    updated_at=datetime.now(timezone.utc),
                ))
                connection.execute(insert(verification_dispatch_outbox).values(
                    project_id=task["project_id"], task_id=task["task_id"], payload=task,
                    status="pending", attempts=0,
                ))
            except IntegrityError as exc:
                raise VerificationTaskConflictError("verification task identity already exists") from exc
        return task

    def pending_dispatches(self, *, limit: int = 100) -> list[dict]:
        with self.engine.connect() as connection:
            rows = connection.execute(select(verification_dispatch_outbox).where(
                verification_dispatch_outbox.c.status == "pending",
            ).order_by(verification_dispatch_outbox.c.created_at).limit(limit)).mappings().all()
        return [dict(row) for row in rows]

    def mark_dispatch_failed(self, task_id: str, error: str) -> None:
        with self.engine.begin() as connection:
            connection.execute(update(verification_dispatch_outbox).where(
                verification_dispatch_outbox.c.task_id == task_id,
                verification_dispatch_outbox.c.status == "pending",
            ).values(attempts=verification_dispatch_outbox.c.attempts + 1,
                     last_error=str(error)[:2000]))

    def mark_dispatched(self, task_id: str) -> None:
        now = datetime.now(timezone.utc)
        with self.engine.begin() as connection:
            connection.execute(update(verification_dispatch_outbox).where(
                verification_dispatch_outbox.c.task_id == task_id,
                verification_dispatch_outbox.c.status == "pending",
            ).values(status="delivered", delivered_at=now, attempts=verification_dispatch_outbox.c.attempts + 1))
            connection.execute(update(verification_tasks).where(
                verification_tasks.c.task_id == task_id,
            ).values(dispatched_at=now, updated_at=now))

    def get(self, project_id: str, task_id: str) -> dict:
        with self.engine.connect() as connection:
            row = connection.execute(select(verification_tasks).where(
                verification_tasks.c.project_id == project_id,
                verification_tasks.c.task_id == task_id,
            )).mappings().first()
            if row is None:
                raise VerificationTaskNotFoundError("verification task was not found")
            return self._payload(connection, dict(row))

    def get_by_id(self, task_id: str) -> dict:
        with self.engine.connect() as connection:
            row = connection.execute(select(verification_tasks).where(
                verification_tasks.c.task_id == task_id,
            )).mappings().first()
            if row is None:
                raise VerificationTaskNotFoundError("verification task was not found")
            return self._payload(connection, dict(row))

    def list_for_project(self, project_id: str, *, limit: int = 100) -> list[dict]:
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise VerificationTaskError("limit must be between 1 and 500")
        with self.engine.connect() as connection:
            rows = connection.execute(select(verification_tasks).where(
                verification_tasks.c.project_id == project_id,
            ).order_by(verification_tasks.c.created_at.desc()).limit(limit)).mappings().all()
            return [self._payload(connection, dict(row)) for row in rows]

    def _payload(self, connection, row: dict) -> dict:
        events = connection.execute(select(verification_task_events).where(
            verification_task_events.c.project_id == row["project_id"],
            verification_task_events.c.task_id == row["task_id"],
        ).order_by(verification_task_events.c.occurred_at, verification_task_events.c.sequence)).mappings().all()
        runs = connection.execute(select(verification_runs).where(
            verification_runs.c.project_id == row["project_id"],
            verification_runs.c.task_id == row["task_id"],
        ).order_by(verification_runs.c.attempt_number)).mappings().all()
        reports = connection.execute(select(verification_reports).where(
            verification_reports.c.project_id == row["project_id"],
            verification_reports.c.task_id == row["task_id"],
        ).order_by(verification_reports.c.created_at)).mappings().all()
        decisions = connection.execute(select(human_decisions).where(
            human_decisions.c.project_id == row["project_id"],
            human_decisions.c.task_id == row["task_id"],
        ).order_by(human_decisions.c.occurred_at)).mappings().all()
        latest_report = dict(reports[-1]) if reports else None
        event_values = []
        for item in events:
            value = dict(item)
            value["occurred_at"] = value["occurred_at"].isoformat()
            event_values.append(value)
        run_values = []
        for item in runs:
            value = dict(item)
            value["started_at"] = value["started_at"].isoformat()
            value["finished_at"] = value["finished_at"].isoformat() if value["finished_at"] else None
            run_values.append(value)
        decision_values = []
        for item in decisions:
            value = dict(item)
            value["occurred_at"] = value["occurred_at"].isoformat()
            decision_values.append(value)
        return {
            "task_id": row["task_id"], "project_id": row["project_id"],
            "repository_url": row["repository_url"], "base_commit_sha": row["base_commit_sha"],
            "target_commit_sha": row["target_commit_sha"], "requirement_snapshot": row["requirement_snapshot"],
            "code_change": row["code_change"], "task_sha256": row["task_sha256"],
            "status": row["task_status"], "requested_attempt": row["requested_attempt"], "created_at": row["created_at"].isoformat(),
            "updated_at": row["updated_at"].isoformat(),
            "dispatched_at": row["dispatched_at"].isoformat() if row["dispatched_at"] else None,
            "events": event_values,
            "runs": run_values,
            "report": latest_report["report"] if latest_report else None,
            "verdict": latest_report["verdict"] if latest_report else None,
            "human_decisions": decision_values,
            "human_decision": decisions[-1]["decision"] if decisions else "pending",
        }

    def sync_execution(self, task_id: str, events: list[dict], report: dict | None = None) -> dict:
        with self.engine.begin() as connection:
            task_row = connection.execute(select(verification_tasks).where(
                verification_tasks.c.task_id == task_id,
            ).with_for_update()).mappings().first()
            if task_row is None:
                raise VerificationTaskNotFoundError("verification task was not found")
            project_id = task_row["project_id"]
            for event in events:
                self._ingest_event(connection, project_id, task_row, event)
            if report is not None:
                self._ingest_report(connection, project_id, task_row, report)
            latest_event = events[-1] if events else None
            if latest_event:
                latest_attempt = connection.execute(select(verification_runs.c.attempt_number).where(
                    verification_runs.c.run_id == latest_event["run_id"],
                )).scalar_one_or_none()
                if latest_attempt == task_row["requested_attempt"]:
                    connection.execute(update(verification_tasks).where(
                        verification_tasks.c.project_id == project_id,
                        verification_tasks.c.task_id == task_id,
                    ).values(task_status=latest_event["status"], updated_at=datetime.now(timezone.utc)))
            refreshed = connection.execute(select(verification_tasks).where(
                verification_tasks.c.project_id == project_id,
                verification_tasks.c.task_id == task_id,
            )).mappings().one()
            return self._payload(connection, dict(refreshed))

    def _ingest_event(self, connection, project_id: str, task_row, event: dict) -> None:
        required = {"schema_version", "event_id", "task_id", "run_id", "sequence", "status", "occurred_at", "details"}
        if not isinstance(event, dict) or set(event) != required or event.get("schema_version") != 2:
            raise VerificationTaskError("execution event does not match schema version 2")
        if event["task_id"] != task_row["task_id"] or event["status"] not in _TASK_STATES - {"queued"}:
            raise VerificationTaskError("execution event identity or status is invalid")
        if not isinstance(event["details"], dict) or type(event["sequence"]) is not int or event["sequence"] < 1:
            raise VerificationTaskError("execution event sequence or details are invalid")
        run_id = event["run_id"]
        if not isinstance(run_id, str) or len(run_id) != 32:
            raise VerificationTaskError("execution event run_id is invalid")
        existing = connection.execute(select(verification_task_events).where(
            verification_task_events.c.event_id == event["event_id"],
        )).mappings().first()
        if existing:
            if existing["details"] != event["details"] or existing["status"] != event["status"] or existing["run_id"] != run_id:
                raise VerificationTaskConflictError("execution event identity was reused with different content")
            return
        run = connection.execute(select(verification_runs).where(verification_runs.c.run_id == run_id)).mappings().first()
        if run is None:
            if event["status"] != "claimed":
                raise VerificationTaskError("the first event for a run must be claimed")
            attempt = connection.execute(select(func.coalesce(func.max(verification_runs.c.attempt_number), 0)).where(
                verification_runs.c.project_id == project_id,
                verification_runs.c.task_id == task_row["task_id"],
            )).scalar_one() + 1
            connection.execute(insert(verification_runs).values(
                run_id=run_id, project_id=project_id, task_id=task_row["task_id"],
                attempt_number=attempt, execution_status="running",
                started_at=_timestamp(event["occurred_at"], "event.occurred_at"),
            ))
        connection.execute(insert(verification_task_events).values(
            event_id=event["event_id"], project_id=project_id, task_id=task_row["task_id"],
            run_id=run_id, sequence=event["sequence"], status=event["status"],
            occurred_at=_timestamp(event["occurred_at"], "event.occurred_at"),
            details=event["details"],
        ))
        if event["status"] in {"completed", "failed", "blocked", "cancelled"}:
            execution_status = event["details"].get("execution_status", event["status"])
            if execution_status not in _EXECUTION_STATES:
                execution_status = "error"
            connection.execute(update(verification_runs).where(
                verification_runs.c.run_id == run_id,
            ).values(execution_status=execution_status,
                     finished_at=_timestamp(event["occurred_at"], "event.occurred_at")))

    def _ingest_report(self, connection, project_id: str, task_row, report: dict) -> None:
        required = {"task_id", "project_id", "repository_url", "base_commit_sha", "target_commit_sha",
                    "task_sha256", "requirement_snapshot_sha256", "diff_sha256", "run_id",
                    "execution_status", "verdict", "summary", "findings", "evidence", "agent"}
        if not isinstance(report, dict) or not required.issubset(report):
            raise VerificationTaskError("verification report is missing required identity or result fields")
        task = dict(task_row)
        identity = {
            "task_id": task["task_id"], "project_id": project_id,
            "repository_url": task["repository_url"], "base_commit_sha": task["base_commit_sha"],
            "target_commit_sha": task["target_commit_sha"], "task_sha256": task["task_sha256"],
            "requirement_snapshot_sha256": task["requirement_snapshot"]["content_sha256"],
            "diff_sha256": task["code_change"]["diff_sha256"],
        }
        if any(report.get(key) != value for key, value in identity.items()):
            raise VerificationTaskError("verification report does not match the immutable task identity")
        if report["execution_status"] not in _EXECUTION_STATES or report["verdict"] not in _VERDICTS:
            raise VerificationTaskError("verification report status or verdict is invalid")
        run = connection.execute(select(verification_runs).where(
            verification_runs.c.run_id == report["run_id"],
            verification_runs.c.project_id == project_id,
            verification_runs.c.task_id == task["task_id"],
        )).mappings().first()
        if run is None:
            raise VerificationTaskError("verification report references an unknown run")
        digest = sha256(_canonical(report)).hexdigest()
        existing = connection.execute(select(verification_reports).where(
            verification_reports.c.run_id == report["run_id"],
        )).mappings().first()
        if existing:
            if existing["content_sha256"] != digest:
                raise VerificationTaskConflictError("a run's verification report is immutable")
            return
        report_id = uuid4().hex
        connection.execute(insert(verification_reports).values(
            report_id=report_id, project_id=project_id, task_id=task["task_id"],
            run_id=report["run_id"], verdict=report["verdict"], content_sha256=digest, report=report,
        ))
        connection.execute(update(verification_runs).where(
            verification_runs.c.run_id == report["run_id"],
        ).values(execution_status=report["execution_status"], verdict=report["verdict"],
                 report=report, agent_metadata=report["agent"],
                 finished_at=datetime.now(timezone.utc)))
        for item in report["evidence"]:
            if not isinstance(item, dict) or not isinstance(item.get("file"), str) or not isinstance(item.get("detail"), str):
                continue
            connection.execute(insert(verification_evidence).values(
                evidence_id=uuid4().hex, project_id=project_id, task_id=task["task_id"],
                run_id=report["run_id"], kind="agent_observation", locator=item["file"],
                metadata={"detail": item["detail"]},
            ))
        connection.execute(update(verification_tasks).where(
            verification_tasks.c.project_id == project_id,
            verification_tasks.c.task_id == task["task_id"],
        ).values(task_status="completed" if report["execution_status"] == "completed" else "failed",
                 updated_at=datetime.now(timezone.utc)))

    def retry(self, project_id: str, task_id: str) -> dict:
        """Request another run without changing the immutable task input."""
        now = datetime.now(timezone.utc)
        with self.engine.begin() as connection:
            task = connection.execute(select(verification_tasks).where(
                verification_tasks.c.project_id == project_id,
                verification_tasks.c.task_id == task_id,
            ).with_for_update()).mappings().first()
            if task is None:
                raise VerificationTaskNotFoundError("verification task was not found")
            if task["task_status"] not in {"completed", "failed", "blocked", "cancelled"}:
                raise VerificationTaskError("only a terminal verification task can be retried")
            outbox = connection.execute(select(verification_dispatch_outbox).where(
                verification_dispatch_outbox.c.task_id == task_id,
            ).with_for_update()).mappings().first()
            if outbox is None:
                raise VerificationTaskError("verification dispatch record is missing")
            connection.execute(update(verification_tasks).where(
                verification_tasks.c.project_id == project_id,
                verification_tasks.c.task_id == task_id,
            ).values(task_status="queued", requested_attempt=verification_tasks.c.requested_attempt + 1,
                     dispatched_at=None, updated_at=now))
            connection.execute(update(verification_dispatch_outbox).where(
                verification_dispatch_outbox.c.task_id == task_id,
            ).values(status="pending", delivered_at=None, last_error=None))
        return self.get(project_id, task_id)

    def append_decision(self, project_id: str, task_id: str, *, decision: str, actor: str, note: str) -> dict:
        if decision not in _DECISIONS:
            raise VerificationTaskError("unsupported human decision")
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 160:
            raise VerificationTaskError("actor must contain 1 to 160 characters")
        if not isinstance(note, str) or len(note) > 8000:
            raise VerificationTaskError("note must not exceed 8000 characters")
        if decision in {"rejected", "accepted_with_follow_up"} and not note.strip():
            raise VerificationTaskError("rejection and follow-up decisions require a note")
        with self.engine.begin() as connection:
            task = connection.execute(select(verification_tasks).where(
                verification_tasks.c.project_id == project_id,
                verification_tasks.c.task_id == task_id,
            ).with_for_update()).mappings().first()
            if task is None:
                raise VerificationTaskNotFoundError("verification task was not found")
            report = connection.execute(select(verification_reports).where(
                verification_reports.c.project_id == project_id,
                verification_reports.c.task_id == task_id,
            ).order_by(verification_reports.c.created_at.desc())).mappings().first()
            if report is None or task["task_status"] not in {"completed", "failed", "blocked", "cancelled"}:
                raise VerificationTaskError("human acceptance requires a terminal task with a published report")
            connection.execute(insert(human_decisions).values(
                decision_id=uuid4().hex, project_id=project_id, task_id=task_id,
                report_id=report["report_id"], decision=decision, actor=actor.strip(), note=note,
            ))
        return self.get(project_id, task_id)

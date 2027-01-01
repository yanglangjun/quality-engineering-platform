"""Immutable verification-task records and human acceptance decisions."""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any

from .repository import JsonVerificationRepository, VerificationRecordConflictError, VerificationRecordNotFoundError

_ID = re.compile(r"^[a-f0-9]{32}$")
_SHA = re.compile(r"^[a-f0-9]{40}$")
_DIGEST = re.compile(r"^[a-f0-9]{64}$")
_TASK_STATUSES = {"queued", "claimed", "prepared", "running", "completed", "failed", "blocked", "cancelled"}
_VERDICTS = {"PASS", "FAIL", "BLOCKED", "INCONCLUSIVE", "NEEDS_HUMAN_REVIEW"}
_DECISIONS = {"accepted", "rejected", "accepted_with_follow_up"}


def _parse_time(value: str, name: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be an ISO-8601 timestamp")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO-8601 timestamp") from exc
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError(f"{name} must include a timezone")
    return result


@dataclass(frozen=True, slots=True)
class IndependentVerificationRecord:
    verification_id: str
    task_id: str
    project_id: str
    repository_url: str
    base_commit_sha: str
    target_commit_sha: str
    requirement_snapshot: dict[str, Any]
    code_change: dict[str, Any]
    task_sha256: str
    created_at: datetime
    updated_at: datetime
    task_status: str = "queued"
    execution_status: str | None = None
    verdict: str | None = None
    provider_id: str = "claude-agent-sdk"
    model_id: str | None = None
    report: dict[str, Any] | None = None
    task_events: tuple[dict[str, Any], ...] = ()
    human_decisions: tuple[dict[str, Any], ...] = ()

    def __post_init__(self):
        for name in ("verification_id", "task_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not _ID.fullmatch(value):
                raise ValueError(f"{name} must be a 32-character lowercase hexadecimal ID")
        if self.verification_id != self.task_id:
            raise ValueError("verification_id must equal task_id")
        if not isinstance(self.project_id, str) or not self.project_id.strip():
            raise ValueError("project_id must not be empty")
        if not isinstance(self.repository_url, str) or not self.repository_url.strip():
            raise ValueError("repository_url must not be empty")
        for name in ("base_commit_sha", "target_commit_sha"):
            if not isinstance(getattr(self, name), str) or not _SHA.fullmatch(getattr(self, name)):
                raise ValueError(f"{name} must be a full lowercase 40-character SHA")
        if self.base_commit_sha == self.target_commit_sha:
            raise ValueError("base and target commits must differ")
        if not isinstance(self.requirement_snapshot, dict) or not isinstance(self.code_change, dict):
            raise ValueError("requirement_snapshot and code_change must be objects")
        for name in ("task_sha256",):
            if not isinstance(getattr(self, name), str) or not _DIGEST.fullmatch(getattr(self, name)):
                raise ValueError(f"{name} must be a lowercase SHA-256 digest")
        if self.task_status not in _TASK_STATUSES:
            raise ValueError("unsupported verification task status")
        if self.execution_status is not None and self.execution_status not in {"completed", "failed", "running", "timed_out", "cancelled", "error"}:
            raise ValueError("unsupported execution status")
        if self.verdict is not None and self.verdict not in _VERDICTS:
            raise ValueError("unsupported verification verdict")
        if self.model_id is not None and (not isinstance(self.model_id, str) or not self.model_id.strip()):
            raise ValueError("model_id must be a non-empty string or None")
        if self.report is not None and not isinstance(self.report, dict):
            raise ValueError("report must be an object or None")
        if not isinstance(self.task_events, tuple) or not isinstance(self.human_decisions, tuple):
            raise ValueError("event histories must be tuples")
        seen = set()
        for event in self.task_events:
            if not isinstance(event, dict) or event.get("task_id") != self.task_id:
                raise ValueError("task event must belong to this task")
            event_id = event.get("event_id")
            if not isinstance(event_id, str) or not _ID.fullmatch(event_id) or event_id in seen:
                raise ValueError("task event IDs must be unique")
            if event.get("status") not in _TASK_STATUSES - {"queued"}:
                raise ValueError("task event has an unsupported status")
            if not isinstance(event.get("details"), dict):
                raise ValueError("task event details must be an object")
            _parse_time(event.get("occurred_at"), "task event occurred_at")
            seen.add(event_id)
        decision_ids = set()
        for decision in self.human_decisions:
            if not isinstance(decision, dict) or decision.get("decision") not in _DECISIONS:
                raise ValueError("human decision has an unsupported decision value")
            decision_id = decision.get("decision_id")
            if not isinstance(decision_id, str) or not _ID.fullmatch(decision_id) or decision_id in decision_ids:
                raise ValueError("human decision IDs must be unique")
            if not isinstance(decision.get("actor"), str) or not decision["actor"].strip():
                raise ValueError("human decision actor must not be empty")
            if not isinstance(decision.get("note"), str):
                raise ValueError("human decision note must be a string")
            if decision["decision"] in {"rejected", "accepted_with_follow_up"} and not decision["note"].strip():
                raise ValueError("rejection and follow-up decisions require a note")
            _parse_time(decision.get("occurred_at"), "human decision occurred_at")
            decision_ids.add(decision_id)
        _parse_time(self.created_at.isoformat(), "created_at")
        _parse_time(self.updated_at.isoformat(), "updated_at")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at cannot precede created_at")

    @property
    def human_decision(self) -> str:
        return self.human_decisions[-1]["decision"] if self.human_decisions else "pending"


class JsonIndependentVerificationRepository:
    """Atomic local persistence for verification records and append-only histories."""

    FORMAT_VERSION = 2

    def __init__(self, root: Path | str):
        self.root = Path(root)
        self.records = self.root / "verification-tasks"
        self._lock_repository = JsonVerificationRepository(self.root)

    def _path(self, verification_id: str) -> Path:
        if not isinstance(verification_id, str) or not _ID.fullmatch(verification_id):
            raise ValueError("invalid verification task ID")
        self.records.mkdir(parents=True, exist_ok=True)
        if self.records.is_symlink():
            raise ValueError("verification task directory must not be a symlink")
        return self.records / (verification_id + ".json")

    def _write(self, path: Path, record: IndependentVerificationRecord) -> None:
        value = asdict(record)
        for key in ("created_at", "updated_at"):
            value[key] = value[key].isoformat()
        payload = {"format_version": self.FORMAT_VERSION, "record": value}
        fd, temporary = tempfile.mkstemp(prefix="." + record.verification_id + "-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
            if os.name != "nt":
                directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
        except Exception:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
            raise

    def _decode(self, path: Path) -> IndependentVerificationRecord:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError("corrupt verification task record") from exc
        if not isinstance(payload, dict) or payload.get("format_version") != self.FORMAT_VERSION:
            raise ValueError("unsupported verification task record format")
        value = payload.get("record")
        if not isinstance(value, dict):
            raise ValueError("verification task record payload must be an object")
        value = dict(value)
        value["created_at"] = _parse_time(value["created_at"], "created_at")
        value["updated_at"] = _parse_time(value["updated_at"], "updated_at")
        value["task_events"] = tuple(value.get("task_events", ()))
        value["human_decisions"] = tuple(value.get("human_decisions", ()))
        record = IndependentVerificationRecord(**value)
        if record.verification_id != path.stem:
            raise ValueError("verification task record identity mismatch")
        return record

    def create(self, record: IndependentVerificationRecord) -> IndependentVerificationRecord:
        path = self._path(record.verification_id)
        with self._lock_repository._lock(path):
            if path.exists():
                raise VerificationRecordConflictError("verification task already exists")
            self._write(path, record)
        return record

    def load(self, verification_id: str) -> IndependentVerificationRecord:
        path = self._path(verification_id)
        if not path.is_file():
            raise VerificationRecordNotFoundError("verification task was not found")
        return self._decode(path)

    def list_for_project(self, project_id: str, *, limit: int = 100) -> tuple[IndependentVerificationRecord, ...]:
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("project_id must not be empty")
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        if not self.records.exists():
            return ()
        values = [self._decode(path) for path in self.records.glob("*.json")]
        values = [item for item in values if item.project_id == project_id]
        return tuple(sorted(values, key=lambda item: (item.created_at, item.verification_id), reverse=True)[:limit])

    def sync_task(self, task: dict[str, Any], events: list[dict[str, Any]], report: dict[str, Any] | None,
                  *, project_id: str | None = None) -> IndependentVerificationRecord:
        task_id = task.get("task_id")
        path = self._path(task_id)
        with self._lock_repository._lock(path):
            immutable_fields = ("project_id", "repository_url", "base_commit_sha", "target_commit_sha",
                                "requirement_snapshot", "code_change", "task_sha256", "created_at")
            if path.exists():
                current = self._decode(path)
                immutable = tuple(getattr(current, name) for name in immutable_fields)
                incoming = tuple(_parse_time(task[name], "created_at") if name == "created_at" else task[name]
                                 for name in immutable_fields)
                if immutable != incoming:
                    raise VerificationRecordConflictError("verification task snapshot changed after registration")
                if list(events[:len(current.task_events)]) != list(current.task_events):
                    raise VerificationRecordConflictError("task event history is not append-only")
                if current.report is not None and report is not None and current.report != report:
                    raise VerificationRecordConflictError("published verification report is immutable")
                latest = events[-1] if events else None
                details = latest.get("details", {}) if latest else {}
                verdict = report.get("test_verdict", report.get("verdict")) if report else details.get("test_verdict")
                execution_status = report.get("execution_status") if report else details.get("execution_status")
                agent = report.get("agent", {}) if report else {}
                updated = replace(current, updated_at=datetime.now(timezone.utc),
                    task_status=latest["status"] if latest else "queued",
                    execution_status=execution_status, verdict=verdict,
                    model_id=agent.get("model") or current.model_id, report=report or current.report,
                    task_events=tuple(events))
                if updated == current:
                    return current
                self._write(path, updated)
                return updated
            created_at = _parse_time(task["created_at"], "created_at")
            latest = events[-1] if events else None
            details = latest.get("details", {}) if latest else {}
            verdict = report.get("test_verdict", report.get("verdict")) if report else details.get("test_verdict")
            execution_status = report.get("execution_status") if report else details.get("execution_status")
            agent = report.get("agent", {}) if report else {}
            record = IndependentVerificationRecord(
                verification_id=task_id, task_id=task_id, project_id=task["project_id"],
                repository_url=task["repository_url"], base_commit_sha=task["base_commit_sha"],
                target_commit_sha=task["target_commit_sha"], requirement_snapshot=task["requirement_snapshot"],
                code_change=task["code_change"], task_sha256=task["task_sha256"],
                created_at=created_at, updated_at=datetime.now(timezone.utc),
                task_status=latest["status"] if latest else "queued", execution_status=execution_status,
                verdict=verdict, model_id=agent.get("model"), report=report, task_events=tuple(events),
            )
            self._write(path, record)
            return record

    def append_decision(self, verification_id: str, *, decision: str, actor: str, note: str) -> IndependentVerificationRecord:
        path = self._path(verification_id)
        with self._lock_repository._lock(path):
            if not path.is_file():
                raise VerificationRecordNotFoundError("verification task was not found")
            current = self._decode(path)
            if current.task_status not in {"completed", "failed", "blocked", "cancelled"} or current.report is None:
                raise ValueError("human acceptance requires a terminal task with a published report")
            entry = {
                "decision_id": __import__("uuid").uuid4().hex, "decision": decision,
                "actor": actor, "note": note, "occurred_at": datetime.now(timezone.utc).isoformat(),
            }
            updated = replace(current, updated_at=datetime.now(timezone.utc),
                              human_decisions=current.human_decisions + (entry,))
            self._write(path, updated)
            return updated

    def delete(self, verification_id: str) -> None:
        path = self._path(verification_id)
        with self._lock_repository._lock(path):
            try:
                path.unlink()
            except FileNotFoundError:
                pass

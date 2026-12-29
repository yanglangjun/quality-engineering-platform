"""Durable V3.4.2 execution-task records.

The task-state JSON document is the enqueue commit point. Immutable snapshots
are written before it; lookup indexes are deliberately derived and rebuildable.
This repository is single-host/single-service-process only.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import hashlib
import json
import os
import re
from pathlib import Path
import tempfile
from typing import Any
from uuid import uuid4


_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def _validate_id(value: str, name: str) -> None:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value) or value in {".", ".."}:
        raise ExecutionTaskError(f"invalid {name}")


def _validate_audit_text(value: Any, name: str, maximum: int) -> None:
    if (not isinstance(value, str) or not value.strip() or len(value) > maximum
            or any(not char.isprintable() for char in value)):
        raise ExecutionTaskError(f"{name} is invalid")


TASK_STATES = {
    "queued", "claimed", "running", "completed", "failed",
    "interrupted", "needs_attention",
}
_TERMINAL = {"completed", "failed", "interrupted", "needs_attention"}


class ExecutionTaskError(ValueError):
    pass


class ExecutionTaskConflict(RuntimeError):
    pass


class ExecutionTaskNotFound(LookupError):
    pass


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _canonical(v) for k, v in sorted(value.items())}
    if isinstance(value, (list, tuple)):
        return [_canonical(v) for v in value]
    return value


def _digest(value: Any) -> str:
    raw = json.dumps(_canonical(value), ensure_ascii=False, sort_keys=True,
                     separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True, slots=True)
class ExecutionTask:
    task_id: str
    project_id: str
    plan_id: str
    run_id: str
    attempt_number: int
    status: str
    snapshot_digest: str
    idempotency_key: str
    operation: str
    request_fingerprint: str
    actor: str
    created_at: str
    updated_at: str
    worker_id: str | None = None
    lease_epoch: int = 0
    task_version: int = 1
    recovery_event_id: str | None = None
    recovery_operation_id: str | None = None
    quarantine_reason: str | None = None
    diagnostics: tuple[str, ...] = ()
    operator_resolution_id: str | None = None
    operator_resolved_by: str | None = None
    operator_resolution_reason: str | None = None
    operator_resolved_at: str | None = None
    operator_resolution_protocol_version: int | None = None

    def __post_init__(self):
        for name in ("task_id", "project_id", "plan_id", "run_id"):
            _validate_id(getattr(self, name), name)
        if not isinstance(self.actor, str) or not self.actor.strip() or len(self.actor) > 200:
            raise ExecutionTaskError("actor is invalid")
        if self.status not in TASK_STATES:
            raise ExecutionTaskError("unsupported execution task state")
        if not isinstance(self.attempt_number, int) or isinstance(self.attempt_number, bool) or self.attempt_number < 1:
            raise ExecutionTaskError("attempt_number must be positive")
        if self.operation not in {"start", "retry"}:
            raise ExecutionTaskError("unsupported task operation")
        if not isinstance(self.idempotency_key, str) or not self.idempotency_key.strip() or len(self.idempotency_key) > 200:
            raise ExecutionTaskError("Idempotency-Key is required and must be at most 200 characters")
        if not isinstance(self.request_fingerprint, str) or len(self.request_fingerprint) != 64:
            raise ExecutionTaskError("request_fingerprint must be SHA-256")
        if not isinstance(self.snapshot_digest, str) or len(self.snapshot_digest) != 64:
            raise ExecutionTaskError("snapshot_digest must be SHA-256")
        if (not isinstance(self.lease_epoch, int) or isinstance(self.lease_epoch, bool)
                or self.lease_epoch < 0):
            raise ExecutionTaskError("lease_epoch must be a non-negative integer")
        if (not isinstance(self.task_version, int) or isinstance(self.task_version, bool)
                or self.task_version < 1):
            raise ExecutionTaskError("task_version must be a positive integer")
        audit_fields = (
            self.operator_resolution_id, self.operator_resolved_by,
            self.operator_resolution_reason, self.operator_resolved_at,
        )
        if any(value is not None for value in audit_fields):
            if any(value is None for value in audit_fields):
                raise ExecutionTaskError("operator resolution audit fields must be complete")
            if not isinstance(self.operator_resolution_id, str) or not _SAFE_ID.fullmatch(self.operator_resolution_id):
                raise ExecutionTaskError("operator_resolution_id is invalid")
            _validate_audit_text(self.operator_resolved_by, "operator_resolved_by", 200)
            _validate_audit_text(self.operator_resolution_reason, "operator_resolution_reason", 1000)
            if not isinstance(self.operator_resolved_at, str):
                raise ExecutionTaskError("operator_resolved_at is invalid")
            try:
                parsed_at = datetime.fromisoformat(
                    self.operator_resolved_at[:-1] + "+00:00"
                    if self.operator_resolved_at.endswith("Z")
                    else self.operator_resolved_at
                )
            except ValueError as exc:
                raise ExecutionTaskError("operator_resolved_at must be an ISO timestamp") from exc
            if ("T" not in self.operator_resolved_at or parsed_at.tzinfo is None
                    or parsed_at.utcoffset() != timezone.utc.utcoffset(parsed_at)):
                raise ExecutionTaskError("operator_resolved_at must be timezone-aware UTC")
        if (self.operator_resolution_protocol_version is not None
                and (not isinstance(self.operator_resolution_protocol_version, int)
                     or isinstance(self.operator_resolution_protocol_version, bool)
                     or self.operator_resolution_protocol_version != 1)):
            raise ExecutionTaskError("unsupported operator resolution protocol version")
        if self.operator_resolution_protocol_version == 1 and self.operator_resolution_id is None:
            raise ExecutionTaskError("operator resolution protocol requires resolution audit fields")
        object.__setattr__(self, "diagnostics", tuple(self.diagnostics))


class JsonExecutionTaskRepository:
    """Atomic task-state repository; snapshots and indexes are non-authoritative."""

    def __init__(self, root: Path | str):
        self.root = Path(root)
        # In-process capability for the owning service; not a Python sandbox.
        self._quarantine_release_capability = object()

    def _project_dir(self, project_id: str) -> Path:
        _validate_id(project_id, "project identifier")
        if self.root.is_symlink():
            raise ExecutionTaskError("task storage root must not be a symlink")
        root = self.root.resolve()
        directory = self.root / project_id
        if directory.is_symlink():
            raise ExecutionTaskError("task project directory must not be a symlink")
        resolved = directory.resolve()
        if resolved.parent != root:
            raise ExecutionTaskError("task storage path escapes root")
        return directory

    def _plan_dir(self, project_id: str, plan_id: str) -> Path:
        _validate_id(plan_id, "plan identifier")
        directory = self._project_dir(project_id) / plan_id
        if directory.is_symlink():
            raise ExecutionTaskError("task plan directory must not be a symlink")
        if directory.resolve().parent != self._project_dir(project_id).resolve():
            raise ExecutionTaskError("task plan path escapes project")
        return directory

    @contextmanager
    def plan_lock(self, project_id: str, plan_id: str):
        directory = self._plan_dir(project_id, plan_id)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / ".enqueue.lock"
        if path.is_symlink():
            raise ExecutionTaskError("task lock must not be a symlink")
        fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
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
            yield
        finally:
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def save_snapshot(self, project_id: str, plan_id: str, task_id: str, snapshot: dict[str, Any]) -> str:
        _validate_id(task_id, "task identifier")
        plan_dir = self._plan_dir(project_id, plan_id)
        directory = plan_dir / "snapshots"
        if directory.is_symlink():
            raise ExecutionTaskError("snapshot directory must not be a symlink")
        directory.mkdir(parents=True, exist_ok=True)
        if directory.is_symlink() or directory.resolve().parent != plan_dir.resolve():
            raise ExecutionTaskError("snapshot directory escapes plan directory")
        digest = _digest(snapshot)
        target = directory / f"{task_id}.json"
        if target.is_symlink():
            raise ExecutionTaskError("snapshot record must not be a symlink")
        if os.path.lexists(target):
            raise ExecutionTaskConflict("snapshot already exists")
        fd, temporary = tempfile.mkstemp(prefix=".snapshot-", suffix=".tmp", dir=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(_canonical(snapshot), stream, ensure_ascii=False, sort_keys=True, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
            self._fsync_dir(directory)
        except Exception:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
            raise
        return digest

    def load_snapshot(self, project_id: str, plan_id: str, task_id: str, expected_digest: str) -> dict[str, Any]:
        _validate_id(task_id, "task identifier")
        plan_dir = self._plan_dir(project_id, plan_id)
        directory = plan_dir / "snapshots"
        if directory.is_symlink() or (directory.exists() and directory.resolve().parent != plan_dir.resolve()):
            raise ExecutionTaskError("snapshot directory must not be a symlink")
        path = directory / f"{task_id}.json"
        if path.is_symlink() or not path.is_file():
            raise ExecutionTaskNotFound("task snapshot was not found")
        value = json.loads(path.read_text(encoding="utf-8"))
        if _digest(value) != expected_digest:
            raise ExecutionTaskError("task snapshot digest mismatch")
        return value


    def _operator_resolution_directory(self, project_id: str, plan_id: str,
                                       bucket: str, *, create: bool = False) -> Path:
        if bucket not in {"intents", "committed", "events"}:
            raise ExecutionTaskError("invalid operator resolution record type")
        plan_dir = self._plan_dir(project_id, plan_id)
        root = plan_dir / "operator-resolutions"
        if root.is_symlink():
            raise ExecutionTaskError("operator resolution storage must not be a symlink")
        if create:
            root.mkdir(parents=True, exist_ok=True)
        if root.exists() and root.resolve().parent != plan_dir.resolve():
            raise ExecutionTaskError("operator resolution storage escapes plan directory")
        directory = root / bucket
        if directory.is_symlink():
            raise ExecutionTaskError("operator resolution record directory must not be a symlink")
        if create:
            directory.mkdir(parents=True, exist_ok=True)
        if directory.exists() and directory.resolve().parent != root.resolve():
            raise ExecutionTaskError("operator resolution record directory escapes its root")
        return directory

    def _operator_resolution_path(self, project_id: str, plan_id: str,
                                  bucket: str, resolution_id: str,
                                  *, create: bool = False) -> Path:
        _validate_id(resolution_id, "operator resolution identifier")
        directory = self._operator_resolution_directory(
            project_id, plan_id, bucket, create=create
        )
        path = directory / f"{resolution_id}.json"
        if path.is_symlink():
            raise ExecutionTaskError("operator resolution record must not be a symlink")
        return path

    @staticmethod
    def _write_immutable_json(path: Path, payload: dict[str, Any]) -> dict[str, Any]:
        canonical = _canonical(payload)
        fd, temporary = tempfile.mkstemp(prefix=".operator-resolution-", suffix=".tmp",
                                         dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(canonical, stream, ensure_ascii=False, sort_keys=True,
                          indent=2, allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary, path)
                JsonExecutionTaskRepository._fsync_dir(path.parent)
                return canonical
            except FileExistsError:
                if path.is_symlink():
                    raise ExecutionTaskError("operator resolution record must not be a symlink")
                existing = json.loads(path.read_text(encoding="utf-8"))
                if existing != canonical:
                    raise ExecutionTaskConflict("operator resolution audit record is immutable")
                return existing
        finally:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass

    @staticmethod
    def _read_immutable_json(path: Path) -> dict[str, Any]:
        if path.is_symlink() or not path.is_file():
            raise ExecutionTaskNotFound("operator resolution record was not found")
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ExecutionTaskError("corrupt operator resolution audit record") from exc
        if not isinstance(value, dict):
            raise ExecutionTaskError("invalid operator resolution audit record")
        return value

    @staticmethod
    def _validate_operator_resolution_intent(intent: dict[str, Any]) -> None:
        required = {
            "schema_version", "resolution_id", "project_id", "plan_id", "task_id",
            "run_id", "operator", "reason", "original_quarantine_reason",
            "from_status", "from_task_version", "to_status", "to_task_version",
            "snapshot_digest", "plan_fingerprint", "p5_run_status", "p5_run_missing",
            "executor_absence_verified", "prepared_at",
        }
        if not isinstance(intent, dict) or set(intent) != required:
            raise ExecutionTaskError("operator resolution intent has an invalid schema")
        if (not isinstance(intent["schema_version"], int)
                or isinstance(intent["schema_version"], bool)
                or intent["schema_version"] != 1):
            raise ExecutionTaskError("unsupported operator resolution intent schema")
        for field in ("resolution_id", "project_id", "plan_id", "task_id", "run_id"):
            _validate_id(intent[field], field)
        _validate_audit_text(intent["operator"], "operator", 200)
        _validate_audit_text(intent["reason"], "operator resolution reason", 1000)
        if intent["original_quarantine_reason"] is not None and (
            not isinstance(intent["original_quarantine_reason"], str)
            or any(not char.isprintable() for char in intent["original_quarantine_reason"])
        ):
            raise ExecutionTaskError("original quarantine reason is invalid")
        if (intent["from_status"] != "needs_attention"
                or intent["to_status"] not in {"completed", "interrupted"}):
            raise ExecutionTaskError("operator resolution intent has an invalid state transition")
        for field in ("from_task_version", "to_task_version"):
            if not isinstance(intent[field], int) or isinstance(intent[field], bool) or intent[field] < 1:
                raise ExecutionTaskError("operator resolution intent version is invalid")
        if intent["to_task_version"] != intent["from_task_version"] + 1:
            raise ExecutionTaskError("operator resolution intent version transition is invalid")
        for field in ("snapshot_digest", "plan_fingerprint"):
            if (not isinstance(intent[field], str)
                    or not re.fullmatch(r"[0-9a-f]{64}", intent[field])):
                raise ExecutionTaskError(f"operator resolution intent {field} is invalid")
        if not isinstance(intent["p5_run_missing"], bool) or intent["executor_absence_verified"] is not True:
            raise ExecutionTaskError("operator resolution verification evidence is invalid")
        if intent["p5_run_missing"]:
            if intent["p5_run_status"] is not None:
                raise ExecutionTaskError("missing P5 Run intent cannot contain a Run status")
        elif intent["p5_run_status"] not in {
            "completed", "failed", "timed_out", "cancelled", "error"
        }:
            raise ExecutionTaskError("operator resolution P5 Run status is invalid")
        if not isinstance(intent["prepared_at"], str):
            raise ExecutionTaskError("operator resolution prepared_at is invalid")
        try:
            parsed = datetime.fromisoformat(
                intent["prepared_at"][:-1] + "+00:00"
                if intent["prepared_at"].endswith("Z") else intent["prepared_at"]
            )
        except ValueError as exc:
            raise ExecutionTaskError("operator resolution prepared_at is invalid") from exc
        if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
            raise ExecutionTaskError("operator resolution prepared_at must be UTC")

    def save_operator_resolution_intent(self, intent: dict[str, Any]) -> dict[str, Any]:
        self._validate_operator_resolution_intent(intent)
        path = self._operator_resolution_path(
            intent["project_id"], intent["plan_id"], "intents",
            intent["resolution_id"], create=True,
        )
        with self._record_lock(path):
            return self._write_immutable_json(path, intent)

    def load_operator_resolution_intent(self, project_id: str, plan_id: str,
                                         resolution_id: str) -> dict[str, Any]:
        path = self._operator_resolution_path(project_id, plan_id, "intents", resolution_id)
        value = self._read_immutable_json(path)
        self._validate_operator_resolution_intent(value)
        return value

    def list_operator_resolution_intents(self, project_id: str,
                                         plan_id: str) -> tuple[dict[str, Any], ...]:
        directory = self._operator_resolution_directory(project_id, plan_id, "intents")
        if not directory.exists():
            return ()
        if any(path.is_symlink() for path in directory.glob("*.json")):
            raise ExecutionTaskError("operator resolution intent must not be a symlink")
        records = []
        for path in sorted(directory.glob("*.json")):
            value = self._read_immutable_json(path)
            self._validate_operator_resolution_intent(value)
            if path.stem != value["resolution_id"]:
                raise ExecutionTaskError("operator resolution intent identifier mismatch")
            records.append(value)
        return tuple(records)

    def mark_operator_resolution_committed(self, intent: dict[str, Any]) -> dict[str, Any]:
        self._validate_operator_resolution_intent(intent)
        marker = {
            "schema_version": 1,
            "resolution_id": intent["resolution_id"],
            "intent_digest": _digest(intent),
            "committed_at": _utcnow(),
        }
        path = self._operator_resolution_path(
            intent["project_id"], intent["plan_id"], "committed",
            intent["resolution_id"], create=True,
        )
        with self._record_lock(path):
            if path.exists():
                existing = self._read_immutable_json(path)
                if (existing.get("schema_version") == 1
                        and existing.get("resolution_id") == intent["resolution_id"]
                        and existing.get("intent_digest") == _digest(intent)):
                    return existing
                raise ExecutionTaskConflict("operator resolution commit marker is immutable")
            return self._write_immutable_json(path, marker)

    def append_operator_resolution_event(self, intent: dict[str, Any]) -> dict[str, Any]:
        self._validate_operator_resolution_intent(intent)
        event = {
            "schema_version": 1,
            "event_type": "operator_resolution_committed",
            "event_id": intent["resolution_id"],
            "intent_digest": _digest(intent),
            **intent,
        }
        path = self._operator_resolution_path(
            intent["project_id"], intent["plan_id"], "events",
            intent["resolution_id"], create=True,
        )
        with self._record_lock(path):
            return self._write_immutable_json(path, event)

    def list_operator_resolution_events(self, project_id: str,
                                         plan_id: str) -> tuple[dict[str, Any], ...]:
        directory = self._operator_resolution_directory(project_id, plan_id, "events")
        if not directory.exists():
            return ()
        if any(path.is_symlink() for path in directory.glob("*.json")):
            raise ExecutionTaskError("operator resolution event must not be a symlink")
        events = []
        for path in sorted(directory.glob("*.json")):
            value = self._read_immutable_json(path)
            if (value.get("schema_version") != 1
                    or value.get("event_type") != "operator_resolution_committed"
                    or path.stem != value.get("event_id")):
                raise ExecutionTaskError("invalid operator resolution event")
            events.append(value)
        return tuple(events)

    def _quarantine_operator_resolution_integrity_conflict(
        self, task: ExecutionTask, message: str
    ) -> ExecutionTask:
        path = self._task_path(task.project_id, task.plan_id, task.task_id)
        with self._record_lock(path):
            current = self._read_task(path)
            if current.task_version != task.task_version:
                raise ExecutionTaskConflict("task changed during audit integrity recovery")
            if current.status in {"completed", "interrupted"} and current.operator_resolution_protocol_version == 1:
                quarantined = replace(
                    current, status="needs_attention",
                    quarantine_reason=current.quarantine_reason or
                        "Operator resolution audit integrity conflict",
                    diagnostics=current.diagnostics + (
                        f"operator resolution audit integrity conflict: {message}",
                    ),
                    task_version=current.task_version + 1, updated_at=_utcnow(),
                )
                self._atomic_json(path, {"format_version": 1, "task": asdict(quarantined)})
                return quarantined
            return current

    def recover_operator_resolutions(self, project_id: str,
                                     plan_id: str) -> dict[str, list[str]]:
        report: dict[str, list[str]] = {"completed": [], "pending": [], "conflicts": []}
        with self.plan_lock(project_id, plan_id):
            try:
                intents = self.list_operator_resolution_intents(project_id, plan_id)
            except Exception as exc:
                intents = ()
                report["conflicts"].append(
                    f"operator resolution intent scan failed: {type(exc).__name__}"
                )
            valid_ids = set()
            for intent in intents:
                resolution_id = intent["resolution_id"]
                valid_ids.add(resolution_id)
                try:
                    task = self.load_task(project_id, plan_id, intent["task_id"])
                    committed = (
                        task.status == intent["to_status"]
                        and task.task_version == intent["to_task_version"]
                        and task.operator_resolution_id == resolution_id
                        and task.operator_resolved_by == intent["operator"]
                        and task.operator_resolution_reason == intent["reason"]
                        and task.operator_resolved_at == intent["prepared_at"]
                        and task.operator_resolution_protocol_version == 1
                        and task.quarantine_reason == intent["original_quarantine_reason"]
                        and task.snapshot_digest == intent["snapshot_digest"]
                    )
                    if committed:
                        self.mark_operator_resolution_committed(intent)
                        self.append_operator_resolution_event(intent)
                        report["completed"].append(resolution_id)
                        continue
                    pending = (
                        task.status == "needs_attention"
                        and task.task_version == intent["from_task_version"]
                        and task.operator_resolution_id is None
                        and task.quarantine_reason == intent["original_quarantine_reason"]
                        and task.snapshot_digest == intent["snapshot_digest"]
                    )
                    if pending:
                        report["pending"].append(resolution_id)
                        continue
                    if task.operator_resolution_protocol_version == 1:
                        self._quarantine_operator_resolution_integrity_conflict(
                            task, f"intent does not match task for {resolution_id}"
                        )
                    report["conflicts"].append(f"intent/task mismatch for {resolution_id}")
                except Exception as exc:
                    try:
                        conflicted_task = self.load_task(
                            project_id, plan_id, intent["task_id"]
                        )
                        if conflicted_task.operator_resolution_protocol_version == 1:
                            self._quarantine_operator_resolution_integrity_conflict(
                                conflicted_task,
                                f"audit record recovery failed for {resolution_id}",
                            )
                    except Exception:
                        pass
                    report["conflicts"].append(
                        f"recovery failed for {resolution_id}: {type(exc).__name__}"
                    )
            try:
                for task in self.list_tasks(project_id, plan_id):
                    if (task.operator_resolution_protocol_version == 1
                            and task.operator_resolution_id not in valid_ids):
                        self._quarantine_operator_resolution_integrity_conflict(
                            task, "committed task has no valid prepared intent"
                        )
                        report["conflicts"].append(
                            f"committed task has no valid intent: {task.operator_resolution_id}"
                        )
            except Exception as exc:
                report["conflicts"].append(
                    f"operator resolution task scan failed: {type(exc).__name__}"
                )
        return report

    def commit_task(self, task: ExecutionTask) -> ExecutionTask:
        if (task.status != "queued" or task.worker_id is not None
                or task.lease_epoch != 0 or task.task_version != 1):
            raise ExecutionTaskConflict(
                "new execution tasks must start queued with no worker, lease epoch 0, and task version 1"
            )
        if any(getattr(task, name) is not None for name in (
            "operator_resolution_id", "operator_resolved_by",
            "operator_resolution_reason", "operator_resolved_at",
        )):
            raise ExecutionTaskConflict("new tasks cannot pre-populate operator resolution audit fields")
        _validate_id(task.task_id, "task identifier")
        plan_dir = self._plan_dir(task.project_id, task.plan_id)
        snapshot_dir = plan_dir / "snapshots"
        snapshot_path = snapshot_dir / f"{task.task_id}.json"
        if snapshot_dir.is_symlink() or snapshot_path.is_symlink() or not snapshot_path.is_file():
            raise ExecutionTaskError("task snapshot must exist before task commit")
        snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        if _digest(snapshot) != task.snapshot_digest:
            raise ExecutionTaskError("task snapshot digest does not match task commit")
        directory = plan_dir / "tasks"
        if directory.is_symlink():
            raise ExecutionTaskError("task directory must not be a symlink")
        directory.mkdir(parents=True, exist_ok=True)
        if directory.is_symlink() or directory.resolve().parent != plan_dir.resolve():
            raise ExecutionTaskError("task directory escapes plan directory")
        path = directory / f"{task.task_id}.json"
        with self._record_lock(path):
            if os.path.lexists(path):
                raise ExecutionTaskConflict("task already exists")
            payload = {"format_version": 1, "task": asdict(task)}
            self._atomic_json(path, payload)
        return task

    def update_task(self, task: ExecutionTask, *, expected_version: int,
                    _quarantine_release_capability=None) -> ExecutionTask:
        path = self._task_path(task.project_id, task.plan_id, task.task_id)
        with self._record_lock(path):
            current = self._read_task(path)
            if current.task_version != expected_version:
                raise ExecutionTaskConflict("task version does not match")
            if task.task_version != expected_version + 1:
                raise ExecutionTaskConflict("task version must increase by one")
            immutable = (
                "task_id", "project_id", "plan_id", "run_id", "attempt_number",
                "snapshot_digest", "idempotency_key", "operation",
                "request_fingerprint", "actor", "created_at",
            )
            if any(getattr(current, name) != getattr(task, name) for name in immutable):
                raise ExecutionTaskConflict("execution task identity and enqueue snapshot are immutable")
            allowed = {
                "queued": {"claimed"},
                "claimed": {"running", "failed", "interrupted", "needs_attention"},
                "running": {"completed", "failed", "interrupted", "needs_attention"},
                "needs_attention": {"completed", "interrupted"},
            }
            if task.status not in allowed.get(current.status, set()):
                raise ExecutionTaskConflict("invalid or terminal execution task state transition")
            if current.status == "needs_attention":
                if _quarantine_release_capability is not self._quarantine_release_capability:
                    raise ExecutionTaskConflict("quarantine release requires the owning service capability")
                if task.status not in {"completed", "interrupted"}:
                    raise ExecutionTaskConflict("quarantine release target state is invalid")
                if not all(getattr(task, name) for name in (
                    "operator_resolution_id", "operator_resolved_by",
                    "operator_resolution_reason", "operator_resolved_at",
                )):
                    raise ExecutionTaskConflict("quarantine release requires a durable operator resolution")
                if task.operator_resolution_id == current.operator_resolution_id:
                    raise ExecutionTaskConflict("operator resolution was already applied")
                if task.operator_resolution_protocol_version != 1:
                    raise ExecutionTaskConflict("quarantine release requires the current durable audit protocol")
                if task.quarantine_reason != current.quarantine_reason:
                    raise ExecutionTaskConflict("original quarantine reason is immutable")
            elif any(getattr(task, name) != getattr(current, name) for name in (
                "operator_resolution_id", "operator_resolved_by",
                "operator_resolution_reason", "operator_resolved_at",
                "operator_resolution_protocol_version",
            )):
                raise ExecutionTaskConflict("operator resolution fields are immutable outside quarantine release")
            if current.status == "queued":
                if not task.worker_id or task.lease_epoch != current.lease_epoch + 1:
                    raise ExecutionTaskConflict("claim requires a worker identity and incremented lease epoch")
            elif task.worker_id != current.worker_id or task.lease_epoch != current.lease_epoch:
                raise ExecutionTaskConflict("worker ownership and lease epoch are immutable after claim")
            self._atomic_json(path, {"format_version": 1, "task": asdict(task)})
        return task

    def load_task(self, project_id: str, plan_id: str, task_id: str) -> ExecutionTask:
        return self._read_task(self._task_path(project_id, plan_id, task_id))

    def list_tasks(self, project_id: str, plan_id: str) -> tuple[ExecutionTask, ...]:
        directory = self._plan_dir(project_id, plan_id) / "tasks"
        if not directory.exists():
            return ()
        if directory.is_symlink():
            raise ExecutionTaskError("task directory must not be a symlink")
        if any(path.is_symlink() for path in directory.glob("*.json")):
            raise ExecutionTaskError("task record files must not be symlinks")
        records = [self._read_task(path) for path in sorted(directory.glob("*.json"))]
        return tuple(sorted(records, key=lambda item: (item.attempt_number, item.created_at, item.task_id)))

    def find_idempotent(self, project_id: str, plan_id: str, actor: str,
                        operation: str, key: str) -> ExecutionTask | None:
        return next((task for task in self.list_tasks(project_id, plan_id)
                     if task.actor == actor and task.operation == operation
                     and task.idempotency_key == key), None)

    def _task_path(self, project_id: str, plan_id: str, task_id: str) -> Path:
        try:
            _validate_id(task_id, "task identifier")
        except ExecutionTaskError as exc:
            raise ExecutionTaskNotFound("execution task was not found") from exc
        path = self._plan_dir(project_id, plan_id) / "tasks" / f"{task_id}.json"
        if path.is_symlink() or path.parent.is_symlink():
            raise ExecutionTaskError("task record path must not contain symlinks")
        if path.parent.resolve().parent != self._plan_dir(project_id, plan_id).resolve():
            raise ExecutionTaskError("task record escapes plan directory")
        if not path.is_file():
            raise ExecutionTaskNotFound("execution task was not found")
        return path

    @contextmanager
    def _record_lock(self, path: Path):
        lock = path.with_name("." + path.name + ".lock")
        if lock.is_symlink():
            raise ExecutionTaskError("task record lock must not be a symlink")
        fd = os.open(lock, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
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
            yield
        finally:
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    @staticmethod
    def _read_task(path: Path) -> ExecutionTask:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if payload.get("format_version") != 1 or not isinstance(payload.get("task"), dict):
                raise ValueError("unsupported task record")
            values = dict(payload["task"])
            values["diagnostics"] = tuple(values.get("diagnostics", ()))
            task = ExecutionTask(**values)
            if path.stem != task.task_id:
                raise ValueError("task ID mismatch")
            return task
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError, KeyError) as exc:
            raise ExecutionTaskError("corrupt execution task record") from exc

    @staticmethod
    def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
        fd, temporary = tempfile.mkstemp(prefix=".task-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
            JsonExecutionTaskRepository._fsync_dir(path.parent)
        except Exception:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass
            raise

    @staticmethod
    def _fsync_dir(directory: Path) -> None:
        if os.name == "nt":
            return
        fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

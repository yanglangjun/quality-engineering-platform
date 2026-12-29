"""Append-only ownership ledger for executor resources.

Records are local durable evidence used for fail-closed recovery. The ledger
never treats an absent record as proof that no resource was created.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any


_SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_EVENTS = {"prepared", "started", "absent", "unknown"}


class ExecutionResourceRegistryError(RuntimeError):
    pass


def process_group_exists(process_group_id: int) -> bool:
    """Return True on presence or uncertainty; False only on ESRCH."""
    if os.name != "posix":
        return True
    try:
        os.killpg(process_group_id, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return True


def process_start_token(pid: int) -> str | None:
    """Linux /proc start-time token, preventing PID-reuse confusion."""
    stat_path = Path(f"/proc/{pid}/stat")
    try:
        raw = stat_path.read_text(encoding="ascii")
        closing = raw.rfind(")")
        if closing < 0:
            return None
        fields = raw[closing + 1:].split()
        # /proc/<pid>/stat field 22; fields begins at field 3.
        return fields[19] if len(fields) > 19 else None
    except (OSError, UnicodeError):
        return None


class ExecutionResourceRegistry:
    """Append-only per-run/per-execution resource lifecycle journal."""

    def __init__(self, root: Path | str):
        self.root = Path(root)

    @staticmethod
    def _validate_id(value: str, name: str) -> None:
        if not isinstance(value, str) or not _SAFE.fullmatch(value) or value in {".", ".."}:
            raise ExecutionResourceRegistryError(f"invalid {name}")

    def _execution_dir(self, run_id: str, execution_id: str, *, create: bool) -> Path:
        self._validate_id(run_id, "run identifier")
        self._validate_id(execution_id, "execution identifier")
        if self.root.is_symlink():
            raise ExecutionResourceRegistryError("resource registry root must not be a symlink")
        if create:
            self.root.mkdir(parents=True, exist_ok=True)
        root = self.root.resolve()
        run_dir = self.root / run_id
        if run_dir.is_symlink():
            raise ExecutionResourceRegistryError("resource run directory must not be a symlink")
        if create:
            run_dir.mkdir(parents=True, exist_ok=True)
        if run_dir.exists() and run_dir.resolve().parent != root:
            raise ExecutionResourceRegistryError("resource run directory escapes registry root")
        execution_dir = run_dir / execution_id
        if execution_dir.is_symlink():
            raise ExecutionResourceRegistryError("resource execution directory must not be a symlink")
        if create:
            execution_dir.mkdir(parents=True, exist_ok=True)
        if execution_dir.exists() and execution_dir.resolve().parent != run_dir.resolve():
            raise ExecutionResourceRegistryError("resource execution directory escapes run directory")
        return execution_dir

    @contextmanager
    def _lock(self, directory: Path):
        lock_path = directory / ".ledger.lock"
        if lock_path.is_symlink():
            raise ExecutionResourceRegistryError("resource ledger lock must not be a symlink")
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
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

    def append(self, *, run_id: str, execution_id: str, executor_kind: str,
               event_type: str, identity: dict[str, Any]) -> dict[str, Any]:
        self._validate_id(run_id, "run identifier")
        self._validate_id(execution_id, "execution identifier")
        if not isinstance(executor_kind, str) or not executor_kind.strip():
            raise ExecutionResourceRegistryError("executor_kind is required")
        if event_type not in _EVENTS:
            raise ExecutionResourceRegistryError("unsupported resource lifecycle event")
        if not isinstance(identity, dict):
            raise ExecutionResourceRegistryError("resource identity must be an object")
        directory = self._execution_dir(run_id, execution_id, create=True)
        with self._lock(directory):
            existing = sorted(directory.glob("[0-9][0-9][0-9][0-9][0-9][0-9]-*.json"))
            sequence = len(existing) + 1
            if existing:
                last = json.loads(existing[-1].read_text(encoding="utf-8"))
                if last.get("sequence") != sequence - 1:
                    raise ExecutionResourceRegistryError("resource ledger sequence is corrupt")
            record = {
                "schema_version": 1,
                "sequence": sequence,
                "run_id": run_id,
                "execution_id": execution_id,
                "executor_kind": executor_kind,
                "event_type": event_type,
                "identity": identity,
                "recorded_at": datetime.now(timezone.utc).isoformat(),
            }
            try:
                encoded = json.dumps(record, ensure_ascii=False, sort_keys=True,
                                     indent=2, allow_nan=False)
            except (TypeError, ValueError) as exc:
                raise ExecutionResourceRegistryError("resource identity is not finite JSON data") from exc
            target = directory / f"{sequence:06d}-{event_type}.json"
            fd, temporary = tempfile.mkstemp(prefix=".resource-", suffix=".tmp", dir=directory)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    stream.write(encoded)
                    stream.write("\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.link(temporary, target)
                self._fsync_dir(directory)
            finally:
                try:
                    os.unlink(temporary)
                except FileNotFoundError:
                    pass
            return record

    def events_for_run(self, run_id: str) -> tuple[dict[str, Any], ...]:
        self._validate_id(run_id, "run identifier")
        if self.root.is_symlink():
            raise ExecutionResourceRegistryError("resource registry root must not be a symlink")
        run_dir = self.root / run_id
        if not run_dir.exists():
            return ()
        if run_dir.is_symlink() or run_dir.resolve().parent != self.root.resolve():
            raise ExecutionResourceRegistryError("resource run directory is unsafe")
        records = []
        for execution_dir in sorted(run_dir.iterdir()):
            if execution_dir.is_symlink() or not execution_dir.is_dir():
                raise ExecutionResourceRegistryError("resource execution directory is unsafe")
            if execution_dir.resolve().parent != run_dir.resolve():
                raise ExecutionResourceRegistryError("resource execution directory escapes run directory")
            for path in sorted(execution_dir.glob("[0-9][0-9][0-9][0-9][0-9][0-9]-*.json")):
                if path.is_symlink():
                    raise ExecutionResourceRegistryError("resource event must not be a symlink")
                try:
                    record = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                    raise ExecutionResourceRegistryError("resource event is corrupt") from exc
                if (not isinstance(record, dict) or record.get("schema_version") != 1
                        or record.get("run_id") != run_id
                        or record.get("execution_id") != execution_dir.name
                        or record.get("event_type") not in _EVENTS
                        or not isinstance(record.get("sequence"), int)
                        or not isinstance(record.get("identity"), dict)):
                    raise ExecutionResourceRegistryError("resource event schema is invalid")
                records.append(record)
        return tuple(sorted(records, key=lambda item: (item["execution_id"], item["sequence"])))

    def latest_for_run(self, run_id: str) -> tuple[dict[str, Any], ...]:
        latest: dict[str, dict[str, Any]] = {}
        for record in self.events_for_run(run_id):
            latest[record["execution_id"]] = record
        return tuple(latest[key] for key in sorted(latest))

class LocalProcessExecutorRecoveryAdapter:
    """Read-only recovery check for persisted POSIX process-group ownership."""

    def __init__(self, registry: ExecutionResourceRegistry):
        self.registry = registry

    def verify_absent(self, *, run_id: str, snapshot: dict) -> bool:
        if not isinstance(snapshot, dict) or snapshot.get("run_id") != run_id:
            return False
        latest = self.registry.latest_for_run(run_id)
        if not latest:
            return False
        for record in latest:
            if record["executor_kind"] != "local-process":
                return False
            identity = record["identity"]
            if record["event_type"] == "absent":
                group_id = identity.get("process_group_id")
                if isinstance(group_id, int) and process_group_exists(group_id):
                    return False
                continue
            if identity.get("platform") != "posix":
                return False
            group_id = identity.get("process_group_id")
            pid = identity.get("pid")
            if (not isinstance(group_id, int) or isinstance(group_id, bool)
                    or not isinstance(pid, int) or isinstance(pid, bool)):
                return False
            if process_group_exists(group_id):
                return False
        return True


    @staticmethod
    def _fsync_dir(directory: Path) -> None:
        if os.name == "nt":
            return
        fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

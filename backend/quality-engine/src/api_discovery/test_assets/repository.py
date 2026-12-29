"""Atomic JSON persistence for test scenarios and cases."""
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
import json
import hashlib
import os
from pathlib import Path
import tempfile
from typing import Any

from .models import TestAssertion, TestCase, TestScenario, TestStep, TEST_ASSET_FORMAT_VERSION, validate_asset_id


def _legacy_migration_marker(target_root: Path, kind: str, asset_id: str) -> Path:
    """Return a marker path only after rejecting symlinked migration directories/files."""
    migration_root = target_root / ".legacy-migrations"
    marker_dir = migration_root / kind
    for directory, expected_parent in ((migration_root, target_root), (marker_dir, migration_root)):
        if directory.is_symlink():
            raise TestAssetConflictError("Legacy migration marker directory must not be a symlink")
        if directory.exists() and not directory.is_dir():
            raise TestAssetConflictError("Legacy migration marker path must be a directory")
        directory.mkdir(parents=False, exist_ok=True)
        if directory.is_symlink() or directory.resolve().parent != expected_parent.resolve():
            raise TestAssetConflictError("Legacy migration marker directory escapes project storage")
    marker = marker_dir / (asset_id + ".sha256")
    if marker.is_symlink():
        raise TestAssetConflictError("Legacy migration marker must not be a symlink")
    if marker.exists() and not marker.is_file():
        raise TestAssetConflictError("Legacy migration marker must be a regular file")
    return marker


def _write_legacy_migration_marker(marker: Path, source_digest: str) -> None:
    """Atomically replace a regular marker without following a marker symlink."""
    if marker.is_symlink():
        raise TestAssetConflictError("Legacy migration marker must not be a symlink")
    marker_dir = marker.parent
    if marker_dir.is_symlink() or not marker_dir.is_dir():
        raise TestAssetConflictError("Legacy migration marker directory is unsafe")
    fd, temporary = tempfile.mkstemp(prefix="." + marker.name + "-", suffix=".tmp", dir=marker_dir)
    try:
        with os.fdopen(fd, "w", encoding="ascii", newline="") as stream:
            stream.write(source_digest + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        if marker.is_symlink():
            raise TestAssetConflictError("Legacy migration marker must not be a symlink")
        os.replace(temporary, marker)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def migrate_legacy_project_assets(root: Path | str, project_id: str) -> None:
    """Copy legacy flat-root assets for one project into its canonical project directory.

    The old V3.2 layout stored assets under <root>/{cases,scenarios}; the
    canonical layout is <root>/<project_id>/{cases,scenarios}. Copies are
    atomic, scoped by the embedded project_id, and never overwrite a
    conflicting canonical asset. Legacy files remain as a recovery source.
    """
    if (not isinstance(project_id, str) or not project_id.strip()
            or project_id in {".", ".."} or "/" in project_id or "\\" in project_id):
        raise ValueError("Invalid project identifier")
    base = Path(root)
    target_root = base / project_id
    target_repo = JsonTestAssetRepository(target_root)
    for kind in ("scenarios", "cases"):
        legacy_dir = base / kind
        if not legacy_dir.is_dir() or legacy_dir.is_symlink():
            continue
        target_dir = target_root / kind
        for source in sorted(legacy_dir.glob("*.json")):
            if source.is_symlink() or not source.is_file():
                continue
            try:
                payload = json.loads(source.read_text(encoding="utf-8"))
                asset = payload["asset"]
                if payload.get("format_version") != TEST_ASSET_FORMAT_VERSION:
                    continue
                if asset.get("project_id") != project_id or asset.get(
                    "scenario_id" if kind == "scenarios" else "case_id"
                ) != source.stem:
                    continue
                validate_asset_id(source.stem)
            except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError, AttributeError):
                continue
            target_root.mkdir(parents=True, exist_ok=True)
            if target_root.is_symlink() or target_dir.is_symlink():
                raise TestAssetConflictError("Project test asset directory must not be a symlink")
            target_dir.mkdir(parents=True, exist_ok=True)
            destination = target_dir / source.name
            with target_repo._asset_lock(destination):
                marker = _legacy_migration_marker(target_root, kind, source.stem)
                source_bytes = source.read_bytes()
                source_digest = hashlib.sha256(source_bytes).hexdigest()
                if destination.exists():
                    try:
                        current = json.loads(destination.read_text(encoding="utf-8"))
                    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                        raise TestAssetConflictError("Canonical test asset is unreadable: " + source.stem) from exc
                    marker_digest = None
                    if marker.is_file():
                        try:
                            marker_digest = marker.read_bytes().decode("ascii").strip()
                        except (OSError, UnicodeError):
                            # Rebuild damaged markers only after validating asset lineage.
                            marker_digest = None
                    if marker_digest == source_digest:
                        # The canonical record has already been imported. It is now
                        # authoritative and may legitimately evolve through lifecycle updates.
                        continue
                    if current != payload:
                        # Recover records migrated by earlier releases that did not
                        # persist a migration marker. Only lifecycle-only divergence
                        # is accepted as the same asset lineage.
                        current_asset = current.get("asset", {})
                        legacy_asset = payload.get("asset", {})
                        current_identity = dict(current_asset)
                        legacy_identity = dict(legacy_asset)
                        for field in ("status", "updated_at"):
                            current_identity.pop(field, None)
                            legacy_identity.pop(field, None)
                        if (current.get("format_version") != payload.get("format_version")
                                or current_identity != legacy_identity
                                or current_asset.get("updated_at", "") < legacy_asset.get("updated_at", "")):
                            raise TestAssetConflictError("Conflicting legacy and project-scoped test asset: " + source.stem)
                    _write_legacy_migration_marker(marker, source_digest)
                    continue
                fd, temporary = tempfile.mkstemp(prefix="." + source.stem + "-", suffix=".tmp", dir=target_dir)
                try:
                    with os.fdopen(fd, "wb") as stream:
                        stream.write(source_bytes)
                        stream.flush()
                        os.fsync(stream.fileno())
                    os.replace(temporary, destination)
                    _write_legacy_migration_marker(marker, source_digest)
                except Exception:
                    try:
                        os.unlink(temporary)
                    except FileNotFoundError:
                        pass
                    raise


class TestAssetNotFoundError(LookupError):
    pass


class TestAssetConflictError(ValueError):
    __test__ = False


def _datetime(value: str | datetime) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(value)


def _scenario(data: dict[str, Any]) -> TestScenario:
    values = dict(data)
    values["created_at"] = _datetime(values["created_at"])
    values["updated_at"] = _datetime(values["updated_at"])
    for key in ("api_refs", "schema_refs", "risk_refs", "requirement_refs", "revision_refs", "tags", "evidence_refs"):
        values[key] = tuple(values.get(key, ()))
    return TestScenario(**values)


def _case(data: dict[str, Any]) -> TestCase:
    values = dict(data)
    values["created_at"] = _datetime(values["created_at"])
    values["updated_at"] = _datetime(values["updated_at"])
    values["steps"] = tuple(TestStep(**item) for item in values.get("steps", ()))
    values["assertions"] = tuple(TestAssertion(**item) for item in values.get("assertions", ()))
    for key in ("api_refs", "schema_refs", "risk_refs", "requirement_refs", "revision_refs", "tags", "evidence_refs", "preconditions"):
        values[key] = tuple(values.get(key, ()))
    return TestCase(**values)


class JsonTestAssetRepository:
    """Store each test asset as an atomic, schema-versioned JSON document.

    Replacing an existing ID requires expected_updated_at as an optimistic
    concurrency guard. A conflicting update is never silently overwritten.
    """
    def __init__(self, root: Path | str = Path(".workspace/test-assets")):
        self.root = Path(root)
        self.scenarios = self.root / "scenarios"
        self.cases = self.root / "cases"

    def save_scenario(self, scenario: TestScenario, *, expected_updated_at: datetime | None = None) -> Path:
        return self._save(self._asset_path(self.scenarios, scenario.scenario_id), scenario, expected_updated_at)

    def save_case(self, case: TestCase, *, expected_updated_at: datetime | None = None) -> Path:
        return self._save(self._asset_path(self.cases, case.case_id), case, expected_updated_at)

    def load_scenario(self, scenario_id: str) -> TestScenario:
        item = _scenario(self._load(self._asset_path(self.scenarios, scenario_id)))
        if item.scenario_id != scenario_id:
            raise ValueError("stored scenario ID does not match requested ID")
        return item

    def load_case(self, case_id: str) -> TestCase:
        item = _case(self._load(self._asset_path(self.cases, case_id)))
        if item.case_id != case_id:
            raise ValueError("stored case ID does not match requested ID")
        return item

    def list_scenarios(self, project_id: str) -> tuple[TestScenario, ...]:
        found = []
        for path in sorted(self.scenarios.glob("*.json")):
            item = self.load_scenario(path.stem)
            if item.project_id == project_id:
                found.append(item)
        return tuple(found)

    def list_cases(self, project_id: str, *, scenario_id: str | None = None) -> tuple[TestCase, ...]:
        found = []
        for path in sorted(self.cases.glob("*.json")):
            item = self.load_case(path.stem)
            if item.project_id == project_id and (scenario_id is None or item.scenario_id == scenario_id):
                found.append(item)
        return tuple(found)

    def _asset_path(self, directory: Path, asset_id: str) -> Path:
        validate_asset_id(asset_id)
        root = self.root.resolve()
        base = directory.resolve()
        if base.parent != root or base.name not in {"scenarios", "cases"}:
            raise ValueError("asset directory escapes repository root")
        path = (base / f"{asset_id}.json").resolve()
        if path.parent != base:
            raise ValueError("asset path escapes repository directory")
        return path

    @contextmanager
    def _asset_lock(self, path: Path):
        """Hold an OS-level per-asset lock across the full read/check/write cycle.

        The lock file is deliberately persistent: unlinking a lock file after
        release can let waiters and new callers lock different inodes.
        """
        lock_path = path.with_name(f".{path.name}.lock")
        flags = os.O_CREAT | os.O_RDWR
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        if hasattr(os, "O_BINARY"):
            flags |= os.O_BINARY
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

    def _save(self, path: Path, asset: TestScenario | TestCase,
              expected_updated_at: datetime | None) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._asset_lock(path):
            return self._save_locked(path, asset, expected_updated_at)

    def _save_locked(self, path: Path, asset: TestScenario | TestCase,
                     expected_updated_at: datetime | None) -> Path:
        if path.exists():
            current = self._load(path)
            current_updated = _datetime(current["updated_at"])
            if expected_updated_at is None or current_updated != expected_updated_at:
                raise TestAssetConflictError("asset already exists; provide matching expected_updated_at")
            if asset.updated_at <= current_updated:
                raise TestAssetConflictError("updated_at must be strictly later than the current asset version")
        elif expected_updated_at is not None:
            raise TestAssetConflictError("cannot update a missing asset")
        payload = {"format_version": TEST_ASSET_FORMAT_VERSION, "asset": asdict(asset)}
        fd, temporary = tempfile.mkstemp(prefix=f".{path.stem}-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, sort_keys=True, indent=2,
                          allow_nan=False, default=_json_default)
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

    def _load(self, path: Path) -> dict[str, Any]:
        if not path.exists():
            raise TestAssetNotFoundError(str(path))
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("format_version") != TEST_ASSET_FORMAT_VERSION:
            raise ValueError(f"unsupported test asset format version: {payload.get('format_version')}")
        return payload["asset"]


def _json_default(value: Any):
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(f"cannot serialize {type(value).__name__}")

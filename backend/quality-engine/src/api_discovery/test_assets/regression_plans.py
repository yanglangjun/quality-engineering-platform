"""Durable, project-scoped regression plans (V3.4.1).

A plan freezes a reviewed case selection and its source fingerprints. Creating
or reading a plan never dispatches an executor.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Any
from uuid import uuid4

from .models import validate_asset_id
from .repository import JsonTestAssetRepository, TestAssetNotFoundError
from .regression import RegressionSelectionError, RegressionSelectionService


class RegressionPlanError(ValueError):
    """Invalid plan request or unavailable plan source."""


class RegressionPlanNotFoundError(LookupError):
    """Plan does not exist in the requested project."""


def _canonical(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _canonical(v) for k, v in sorted(value.items())}
    if isinstance(value, (tuple, list)):
        return [_canonical(v) for v in value]
    return value


def _fingerprint(value: Any) -> str:
    raw = json.dumps(_canonical(value), ensure_ascii=False, sort_keys=True,
                     separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True, slots=True)
class RegressionPlan:
    plan_id: str
    project_id: str
    diff_id: str
    base_snapshot_id: str
    head_snapshot_id: str
    base_revision: str
    head_revision: str
    selected_case_ids: tuple[str, ...]
    case_fingerprints: dict[str, dict[str, str]]
    changed_assets: dict[str, list[str]]
    impacted_assets: dict[str, list[str]]
    impacted_asset_keys: tuple[str, ...]
    coverage_gaps: tuple[dict[str, str], ...]
    selection_fingerprint: str
    request_fingerprint: str
    status: str
    created_at: str
    created_by: str
    note: str = ""
    stale_reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return _canonical(asdict(self))


class JsonRegressionPlanRepository:
    """Atomic JSON plan storage with process-safe per-project idempotency lock."""
    def __init__(self, root: Path | str):
        self.root = Path(root)

    def _project_dir(self, project_id: str) -> Path:
        if not isinstance(project_id, str) or not project_id.strip() or project_id in {".", ".."} or "/" in project_id or "\\" in project_id:
            raise RegressionPlanError("Invalid project identifier")
        path = (self.root / project_id).resolve()
        if path.parent != self.root.resolve():
            raise RegressionPlanError("Plan storage path escapes root")
        return path

    @contextmanager
    def _lock(self, directory: Path):
        directory.mkdir(parents=True, exist_ok=True)
        lock_path = directory / ".plans.lock"
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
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

    @contextmanager
    def execution_lock(self, project_id: str, plan_id: str):
        """Serialize explicit starts for one plan across processes on this host."""
        try:
            validate_asset_id(plan_id, "plan_id")
        except ValueError as exc:
            raise RegressionPlanNotFoundError("Regression plan was not found") from exc
        directory = self._project_dir(project_id)
        plan_path = directory / (plan_id + ".json")
        if (not directory.is_dir() or plan_path.is_symlink() or not plan_path.is_file()):
            raise RegressionPlanNotFoundError("Regression plan was not found")
        lock_path = directory / f".{plan_id}.execution.lock"
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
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

    def save_idempotent(self, plan: RegressionPlan) -> RegressionPlan:
        directory = self._project_dir(plan.project_id)
        with self._lock(directory):
            for path in directory.glob("*.json"):
                current = self._read(path)
                if current.get("request_fingerprint") == plan.request_fingerprint:
                    return self._from_dict(current)
            path = directory / (plan.plan_id + ".json")
            payload = {"format_version": 1, "plan": plan.to_dict()}
            fd, temporary = tempfile.mkstemp(prefix=".plan-", suffix=".tmp", dir=directory)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    json.dump(payload, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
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
        return plan

    def load(self, project_id: str, plan_id: str) -> RegressionPlan:
        try:
            validate_asset_id(plan_id, "plan_id")
        except ValueError as exc:
            raise RegressionPlanNotFoundError("Regression plan was not found") from exc
        path = self._project_dir(project_id) / (plan_id + ".json")
        if not path.is_file():
            raise RegressionPlanNotFoundError("Regression plan was not found")
        data = self._read(path)
        plan = self._from_dict(data)
        if plan.project_id != project_id or plan.plan_id != plan_id:
            raise RegressionPlanNotFoundError("Regression plan was not found")
        return plan

    def list(self, project_id: str) -> tuple[RegressionPlan, ...]:
        directory = self._project_dir(project_id)
        if not directory.exists():
            return ()
        plans = [self._from_dict(self._read(path)) for path in sorted(directory.glob("*.json"))]
        return tuple(sorted((p for p in plans if p.project_id == project_id),
                            key=lambda p: (p.created_at, p.plan_id), reverse=True))

    def update_status(self, plan: RegressionPlan) -> RegressionPlan:
        directory = self._project_dir(plan.project_id)
        path = directory / (plan.plan_id + ".json")
        with self._lock(directory):
            current = self._from_dict(self._read(path))
            if current.project_id != plan.project_id or current.plan_id != plan.plan_id:
                raise RegressionPlanNotFoundError("Regression plan was not found")
            payload = {"format_version": 1, "plan": plan.to_dict()}
            fd, temporary = tempfile.mkstemp(prefix=".plan-", suffix=".tmp", dir=directory)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    json.dump(payload, stream, ensure_ascii=False, sort_keys=True, indent=2)
                    stream.write("\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, path)
            except Exception:
                try: os.unlink(temporary)
                except FileNotFoundError: pass
                raise
        return plan

    @staticmethod
    def _read(path: Path) -> dict[str, Any]:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise RegressionPlanError("Stored regression plan is corrupt") from exc
        if not isinstance(payload, dict) or payload.get("format_version") != 1 or not isinstance(payload.get("plan"), dict):
            raise RegressionPlanError("Unsupported regression plan format")
        return payload["plan"]

    @staticmethod
    def _from_dict(data: dict[str, Any]) -> RegressionPlan:
        values = dict(data)
        for key in ("selected_case_ids", "impacted_asset_keys", "coverage_gaps", "stale_reasons"):
            values[key] = tuple(values.get(key, ()))
        return RegressionPlan(**values)


class RegressionPlanService:
    """Persist validated human selections; deliberately has no executor dependency."""
    def __init__(self, projects, regression: RegressionSelectionService,
                 test_asset_root: Path | str, plan_root: Path | str):
        self.projects = projects
        self.regression = regression
        self.assets_root = Path(test_asset_root)
        self.repository = JsonRegressionPlanRepository(plan_root)

    def create(self, project_id: str, diff_id: str, selected_case_ids: list[str],
               note: str = "", actor: str = "local-user") -> dict[str, Any]:
        self.projects.get(project_id)
        if not isinstance(selected_case_ids, list) or not selected_case_ids:
            raise RegressionPlanError("Select at least one test case")
        if any(not isinstance(v, str) or not v.strip() for v in selected_case_ids):
            raise RegressionPlanError("selected_case_ids must contain non-empty strings")
        if len(selected_case_ids) != len(set(selected_case_ids)):
            raise RegressionPlanError("selected_case_ids must not contain duplicates")
        if not isinstance(note, str) or len(note) > 2000:
            raise RegressionPlanError("note must be a string of at most 2000 characters")
        if not isinstance(actor, str) or not actor.strip():
            raise RegressionPlanError("actor must not be empty")

        try:
            selection = self.regression.build(project_id, diff_id)
        except RegressionSelectionError as exc:
            raise RegressionPlanError(str(exc)) from exc
        candidate_ids = {item["case_id"] for item in selection["candidates"]}
        if not set(selected_case_ids) <= candidate_ids:
            raise RegressionPlanError("Selected cases must belong to the current Diff candidate set")

        assets = JsonTestAssetRepository(self.assets_root / project_id)
        fingerprints = {}
        for case_id in selected_case_ids:
            try:
                case = assets.load_case(case_id)
            except (TestAssetNotFoundError, ValueError) as exc:
                raise RegressionPlanError("A selected test case is unavailable") from exc
            if case.project_id != project_id:
                raise RegressionPlanError("Selected test case belongs to another project")
            if case.status != "approved":
                raise RegressionPlanError("Only approved test cases can be added to a regression plan")
            fingerprints[case_id] = {
                "updated_at": case.updated_at.isoformat(),
                "sha256": _fingerprint(asdict(case)),
            }
        request_fingerprint = _fingerprint({
            "project_id": project_id, "diff_id": diff_id,
            "selected_case_ids": sorted(selected_case_ids), "note": note, "actor": actor,
            "selection_fingerprint": _fingerprint(fingerprints),
        })
        plan_id = "plan-" + request_fingerprint[:32]
        plan = RegressionPlan(
            plan_id=plan_id, project_id=project_id, diff_id=diff_id,
            base_snapshot_id=selection["base_snapshot_id"], head_snapshot_id=selection["head_snapshot_id"],
            base_revision=selection["base_revision"], head_revision=selection["head_revision"],
            selected_case_ids=tuple(sorted(selected_case_ids)), case_fingerprints=fingerprints,
            changed_assets=selection["changed_assets"], impacted_assets=selection["impacted_assets"],
            impacted_asset_keys=tuple(selection["impacted_asset_keys"]),
            coverage_gaps=tuple(selection["coverage_gaps"]),
            selection_fingerprint=_fingerprint(fingerprints),
            request_fingerprint=request_fingerprint, status="ready",
            created_at=datetime.now(timezone.utc).isoformat(), created_by=actor.strip(), note=note.strip(),
        )
        return self._serialize(self.repository.save_idempotent(plan))

    def list(self, project_id: str) -> dict[str, Any]:
        self.projects.get(project_id)
        return {"plans": [self._serialize(self._refresh(p)) for p in self.repository.list(project_id)]}

    def get(self, project_id: str, plan_id: str) -> dict[str, Any]:
        self.projects.get(project_id)
        return self._serialize(self._refresh(self.repository.load(project_id, plan_id)))

    def _refresh(self, plan: RegressionPlan) -> RegressionPlan:
        if plan.status == "retired":
            return plan
        assets = JsonTestAssetRepository(self.assets_root / plan.project_id)
        reasons = []
        try:
            current_selection = self.regression.build(plan.project_id, plan.diff_id)
            if (current_selection["base_snapshot_id"], current_selection["head_snapshot_id"]) != (
                plan.base_snapshot_id, plan.head_snapshot_id
            ):
                reasons.append("Diff 快照引用已变化")
            current_candidates = {item["case_id"] for item in current_selection["candidates"]}
            if not set(plan.selected_case_ids) <= current_candidates:
                reasons.append("所选用例已不属于当前 Diff 候选集")
        except (RegressionSelectionError, KeyError, ValueError):
            reasons.append("原始 Diff 或快照已不可用")
        for case_id in plan.selected_case_ids:
            try:
                case = assets.load_case(case_id)
                current = {"updated_at": case.updated_at.isoformat(), "sha256": _fingerprint(asdict(case))}
                if current != plan.case_fingerprints[case_id]:
                    reasons.append("测试用例已变更：" + case_id)
                if case.status != "approved":
                    reasons.append("测试用例不再处于 approved：" + case_id)
            except (TestAssetNotFoundError, ValueError, KeyError):
                reasons.append("测试用例已不可用：" + case_id)
        if reasons and plan.status != "stale":
            plan = self.repository.update_status(RegressionPlan(**{
                **asdict(plan), "status": "stale", "stale_reasons": tuple(sorted(set(reasons)))
            }))
        return plan

    @staticmethod
    def _serialize(plan: RegressionPlan) -> dict[str, Any]:
        return plan.to_dict()

class RegressionPlanExecutionService:
    """Explicitly start immutable plan attempts through the existing P5 run service.

    The per-plan OS lock is held through synchronous dispatch and reconciliation.
    This guarantees single-host mutual exclusion; it is not distributed locking.
    """

    def __init__(self, plans: RegressionPlanService, verification_runs,
                 verification_records, policy):
        self.plans = plans
        self.verification_runs = verification_runs
        self.verification_records = verification_records
        self.policy = policy

    def start(self, project_id: str, plan_id: str, actor: str):
        if not isinstance(actor, str) or not actor.strip():
            raise RegressionPlanError("actor must not be empty")
        with self.plans.repository.execution_lock(project_id, plan_id):
            plan = self.plans.get(project_id, plan_id)
            if plan["status"] != "ready":
                reasons = "; ".join(plan.get("stale_reasons", ()))
                raise RegressionPlanError(
                    "Only a ready regression plan can execute" + (f": {reasons}" if reasons else "")
                )
            previous = self.verification_records.list_plan_runs(project_id, plan_id)
            if any(run.status in {"queued", "running"} for run in previous):
                raise RegressionPlanError("A regression plan already has an active execution attempt")
            attempt_number = max((run.attempt_number or 0 for run in previous), default=0) + 1
            run_id = "run-" + uuid4().hex
            return self.verification_runs.execute(
                run_id=run_id,
                project_id=project_id,
                revision=plan["head_revision"],
                case_ids=tuple(plan["selected_case_ids"]),
                policy=self.policy,
                plan_id=plan_id,
                diff_id=plan["diff_id"],
                attempt_number=attempt_number,
                triggered_by=actor.strip(),
                expected_case_fingerprints=plan["case_fingerprints"],
            )


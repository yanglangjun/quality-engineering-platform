from dataclasses import replace
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import time
import shutil
import threading

import pytest

from api_discovery.verification.execution_tasks import (
    ExecutionTask, ExecutionTaskConflict, ExecutionTaskError,
    JsonExecutionTaskRepository,
)
import api_discovery.verification.durable_execution as durable_execution_module
from api_discovery.verification.durable_execution import DurableRegressionExecutionService


def _task(**overrides):
    values = dict(
        task_id="task-1", project_id="project-1", plan_id="plan-1",
        run_id="run-1", attempt_number=1, status="queued",
        snapshot_digest="a" * 64, idempotency_key="key-1",
        operation="start", request_fingerprint="b" * 64,
        actor="operator", created_at=datetime.now(timezone.utc).isoformat(),
        updated_at=datetime.now(timezone.utc).isoformat(),
    )
    values.update(overrides)
    return ExecutionTask(**values)


def test_task_snapshot_then_authoritative_task_commit(tmp_path):
    repo = JsonExecutionTaskRepository(tmp_path / "tasks")
    snapshot = {"head_revision": "abc", "selected_case_ids": ["case-1"]}
    digest = repo.save_snapshot("project-1", "plan-1", "task-1", snapshot)
    assert repo.load_snapshot("project-1", "plan-1", "task-1", digest) == snapshot
    task = _task(snapshot_digest=digest)
    repo.commit_task(task)
    assert repo.load_task("project-1", "plan-1", "task-1") == task


def test_orphan_snapshot_does_not_allocate_task_or_attempt(tmp_path):
    repo = JsonExecutionTaskRepository(tmp_path / "tasks")
    repo.save_snapshot("project-1", "plan-1", "orphan-task", {"revision": "abc"})
    assert repo.list_tasks("project-1", "plan-1") == ()


def test_snapshot_digest_mismatch_fails_closed(tmp_path):
    repo = JsonExecutionTaskRepository(tmp_path / "tasks")
    digest = repo.save_snapshot("project-1", "plan-1", "task-1", {"revision": "abc"})
    with pytest.raises(ExecutionTaskError, match="digest"):
        repo.load_snapshot("project-1", "plan-1", "task-1", "0" * 64)


def test_task_update_uses_optimistic_version(tmp_path):
    repo = JsonExecutionTaskRepository(tmp_path / "tasks")
    digest = repo.save_snapshot("project-1", "plan-1", "task-1", {"revision": "abc"})
    task = _task(snapshot_digest=digest)
    repo.commit_task(task)
    changed = replace(task, status="claimed", worker_id="worker-1", lease_epoch=1, task_version=2)
    repo.update_task(changed, expected_version=1)
    with pytest.raises(ExecutionTaskConflict, match="version"):
        repo.update_task(replace(changed, status="running", task_version=2), expected_version=1)


class _Plans:
    def get(self, project_id, plan_id):
        return {
            "status": "ready", "plan_id": plan_id, "project_id": project_id,
            "diff_id": "diff-1", "base_revision": "base", "head_revision": "head",
            "selected_case_ids": ["case-1"], "case_fingerprints": {"case-1": {"updated_at": "x", "sha256": "y"}},
            "selection_fingerprint": "f" * 64,
        }


class _Runs:
    def __init__(self):
        self.calls = []

    def execute(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(run=SimpleNamespace(status="completed"))


class _Records:
    def list_plan_runs(self, project_id, plan_id):
        return ()


def test_enqueue_is_idempotent_and_worker_uses_frozen_revision(tmp_path):
    runs = _Runs()
    service = DurableRegressionExecutionService(
        plans=_Plans(), verification_runs=runs, verification_records=_Records(),
        policy="server-policy", task_root=tmp_path / "tasks",
        verification_root=tmp_path / "verification",
    )
    service.start()
    try:
        first = service.enqueue("project-1", "plan-1", "operator", "start-key")
        duplicate = service.enqueue("project-1", "plan-1", "operator", "start-key")
        assert duplicate.task_id == first.task_id
        deadline = time.monotonic() + 5
        current = service.get_task("project-1", "plan-1", first.task_id)
        while current.status not in {"completed", "failed", "needs_attention"} and time.monotonic() < deadline:
            time.sleep(0.02)
            current = service.get_task("project-1", "plan-1", first.task_id)
        assert current.status == "completed"
        assert len(runs.calls) == 1
        assert runs.calls[0]["revision"] == "head"
        assert runs.calls[0]["case_ids"] == ("case-1",)
    finally:
        service.stop()


def test_owner_lock_rejects_second_service_for_same_data_root(tmp_path):
    kwargs = dict(
        plans=_Plans(), verification_runs=_Runs(), verification_records=_Records(),
        policy="server-policy", task_root=tmp_path / "tasks",
        verification_root=tmp_path / "verification",
    )
    first = DurableRegressionExecutionService(**kwargs)
    second = DurableRegressionExecutionService(**kwargs)
    first.start()
    try:
        with pytest.raises(Exception, match="another service owns"):
            second.start()
    finally:
        first.stop()


def test_task_paths_reject_traversal_and_windows_separators(tmp_path):
    repo = JsonExecutionTaskRepository(tmp_path / "tasks")
    with pytest.raises(ExecutionTaskError):
        repo.save_snapshot("project-1", "plan-1", "../../escape", {"revision": "x"})
    with pytest.raises(ExecutionTaskError):
        repo.save_snapshot("project-1", "plan-1", r"..\\escape", {"revision": "x"})
    with pytest.raises(ExecutionTaskError):
        _task(project_id=r"project\\escape")


def test_task_and_snapshot_directories_reject_symlinks(tmp_path):
    repo = JsonExecutionTaskRepository(tmp_path / "tasks")
    outside = tmp_path / "outside"
    outside.mkdir()
    plan_dir = repo._plan_dir("project-1", "plan-1")
    plan_dir.mkdir(parents=True)
    (plan_dir / "tasks").symlink_to(outside, target_is_directory=True)
    digest = repo.save_snapshot("project-1", "plan-1", "task-1", {"revision": "x"})
    with pytest.raises(ExecutionTaskError, match="task directory"):
        repo.commit_task(_task(snapshot_digest=digest))
    (plan_dir / "tasks").unlink()
    shutil.rmtree(plan_dir / "snapshots")
    (plan_dir / "snapshots").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ExecutionTaskError, match="snapshot directory"):
        repo.load_snapshot("project-1", "plan-1", "task-1", digest)


def test_commit_task_requires_matching_persisted_snapshot(tmp_path):
    repo = JsonExecutionTaskRepository(tmp_path / "tasks")
    with pytest.raises(ExecutionTaskError, match="snapshot"):
        repo.commit_task(_task())


def test_stop_timeout_rejects_enqueue_and_releases_owner_after_worker_exit(tmp_path):
    entered = threading.Event()
    release = threading.Event()

    class BlockingRuns(_Runs):
        def execute(self, **kwargs):
            entered.set()
            release.wait(5)
            return SimpleNamespace(run=SimpleNamespace(status="completed"))

    kwargs = dict(
        plans=_Plans(), verification_runs=BlockingRuns(), verification_records=_Records(),
        policy="server-policy", task_root=tmp_path / "tasks",
        verification_root=tmp_path / "verification",
    )
    service = DurableRegressionExecutionService(**kwargs)
    service.start()
    service.enqueue("project-1", "plan-1", "operator", "slow-key")
    assert entered.wait(2)
    service.stop(grace_seconds=0.01)
    with pytest.raises(Exception, match="not accepting work"):
        service.enqueue("project-1", "plan-1", "operator", "late-key")
    assert service._owner_fd is not None
    release.set()
    deadline = time.monotonic() + 3
    while service._owner_fd is not None and time.monotonic() < deadline:
        time.sleep(0.02)
    assert service._owner_fd is None
    replacement = DurableRegressionExecutionService(**kwargs)
    replacement.start()
    replacement.stop()


def test_stop_waits_for_inflight_enqueue_commit_before_releasing_owner(tmp_path):
    entered = threading.Event()
    release = threading.Event()
    enqueue_done = threading.Event()
    stop_done = threading.Event()
    errors = []

    class BlockingPlans(_Plans):
        def get(self, project_id, plan_id):
            entered.set()
            assert release.wait(3)
            return super().get(project_id, plan_id)

    service = DurableRegressionExecutionService(
        plans=BlockingPlans(), verification_runs=_Runs(), verification_records=_Records(),
        policy="server-policy", task_root=tmp_path / "tasks",
        verification_root=tmp_path / "verification",
    )
    service.start()

    def enqueue():
        try:
            service.enqueue("project-1", "plan-1", "operator", "race-key")
        except Exception as exc:
            errors.append(exc)
        finally:
            enqueue_done.set()

    def stop():
        service.stop(grace_seconds=2)
        stop_done.set()

    enqueue_thread = threading.Thread(target=enqueue)
    enqueue_thread.start()
    assert entered.wait(2)
    stop_thread = threading.Thread(target=stop)
    stop_thread.start()
    time.sleep(0.05)
    assert not stop_done.is_set()
    assert service._owner_fd is not None
    release.set()
    enqueue_thread.join(3)
    stop_thread.join(3)
    assert enqueue_done.is_set() and stop_done.is_set()
    assert not errors
    assert service._owner_fd is None



def test_stop_waits_for_inflight_start_before_returning(tmp_path, monkeypatch):
    entered_open = threading.Event()
    release_open = threading.Event()
    start_done = threading.Event()
    stop_done = threading.Event()
    errors = []
    real_open = durable_execution_module.os.open

    def blocking_open(path, *args, **kwargs):
        if Path(path).name == ".qe-service-owner.lock":
            entered_open.set()
            assert release_open.wait(3)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(durable_execution_module.os, "open", blocking_open)
    service = DurableRegressionExecutionService(
        plans=_Plans(), verification_runs=_Runs(), verification_records=_Records(),
        policy="server-policy", task_root=tmp_path / "tasks",
        verification_root=tmp_path / "verification",
    )

    def start():
        try:
            service.start()
        except Exception as exc:
            errors.append(exc)
        finally:
            start_done.set()

    def stop():
        service.stop(grace_seconds=2)
        stop_done.set()

    start_thread = threading.Thread(target=start)
    start_thread.start()
    assert entered_open.wait(2)
    stop_thread = threading.Thread(target=stop)
    stop_thread.start()
    time.sleep(0.05)
    assert not stop_done.is_set()
    release_open.set()
    start_thread.join(3)
    stop_thread.join(3)

    assert start_done.is_set() and stop_done.is_set()
    assert not errors
    assert service._owner_fd is None
    assert service._stopping is True
    assert not any(thread.is_alive() for thread in service._threads)



def test_worker_thread_start_failure_rolls_back_owner_and_partial_pool(tmp_path, monkeypatch):
    real_start = threading.Thread.start

    def fail_second_worker(thread):
        if thread.name == "qe-task-worker-2":
            raise RuntimeError("simulated thread start failure")
        return real_start(thread)

    monkeypatch.setattr(threading.Thread, "start", fail_second_worker)
    kwargs = dict(
        plans=_Plans(), verification_runs=_Runs(), verification_records=_Records(),
        policy="server-policy", task_root=tmp_path / "tasks",
        verification_root=tmp_path / "verification", worker_count=2,
    )
    service = DurableRegressionExecutionService(**kwargs)
    snapshot = {"head_revision": "head", "selected_case_ids": ["case-1"]}
    digest = service.repository.save_snapshot("project-1", "plan-1", "task-queued", snapshot)
    service.repository.commit_task(_task(
        task_id="task-queued", snapshot_digest=digest,
    ))

    with pytest.raises(RuntimeError, match="simulated thread start failure"):
        service.start()

    deadline = time.monotonic() + 3
    while service._owner_fd is not None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert service._owner_fd is None
    assert service._stopping is True
    assert service._threads == []
    assert not any(thread.is_alive() for thread in service._threads)
    assert service.list_tasks("project-1", "plan-1")[0].status == "queued"
    assert service.verification_runs.calls == []

    monkeypatch.setattr(threading.Thread, "start", real_start)
    replacement = DurableRegressionExecutionService(**kwargs)
    replacement.start()
    try:
        assert replacement._owner_fd is not None
        assert len(replacement._threads) == 2
    finally:
        replacement.stop()



def test_startup_rollback_worker_fatal_path_does_not_deadlock_lifecycle_lock(tmp_path, monkeypatch):
    real_start = threading.Thread.start
    fatal_lock_acquired = threading.Event()

    def fail_second_worker(thread):
        if thread.name == "qe-task-worker-2":
            raise RuntimeError("simulated thread start failure")
        return real_start(thread)

    monkeypatch.setattr(threading.Thread, "start", fail_second_worker)
    service = DurableRegressionExecutionService(
        plans=_Plans(), verification_runs=_Runs(), verification_records=_Records(),
        policy="server-policy", task_root=tmp_path / "tasks",
        verification_root=tmp_path / "verification", worker_count=2,
    )

    def fatal_worker():
        service._worker_start_gate.wait()
        try:
            raise ValueError("simulated worker fatal")
        except Exception:
            with service._lifecycle_lock:
                service._fatal = True
                service._stopping = True
                service._stop.set()
                fatal_lock_acquired.set()

    service._worker = fatal_worker
    with pytest.raises(RuntimeError, match="simulated thread start failure"):
        service.start()

    assert fatal_lock_acquired.wait(2), "worker fatal path was blocked by startup join"
    deadline = time.monotonic() + 3
    while service._owner_fd is not None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert service._owner_fd is None
    assert service._fatal is True
    assert service._threads == []



def test_startup_rollback_reaper_start_failure_joins_outside_lock(tmp_path, monkeypatch):
    real_start = threading.Thread.start

    def fail_worker_and_reaper(thread):
        if thread.name in {"qe-task-worker-2", "qe-task-worker-startup-reaper"}:
            raise RuntimeError(f"simulated start failure: {thread.name}")
        return real_start(thread)

    monkeypatch.setattr(threading.Thread, "start", fail_worker_and_reaper)
    service = DurableRegressionExecutionService(
        plans=_Plans(), verification_runs=_Runs(), verification_records=_Records(),
        policy="server-policy", task_root=tmp_path / "tasks",
        verification_root=tmp_path / "verification", worker_count=2,
    )

    with pytest.raises(RuntimeError, match="qe-task-worker-2"):
        service.start()

    assert service._owner_fd is None
    assert service._threads == []
    assert not any(thread.is_alive() for thread in service._threads)


@pytest.mark.parametrize("lookup_error", [OSError("storage unavailable"), ValueError("corrupt run record")])
def test_p5_run_lookup_failure_quarantines_instead_of_marking_failed(tmp_path, lookup_error):
    class FailingRuns:
        def execute(self, **kwargs):
            raise RuntimeError("dispatch outcome unknown")

    class UnreadableRecords:
        def load_run(self, run_id):
            raise lookup_error

    service = DurableRegressionExecutionService(
        plans=_Plans(), verification_runs=FailingRuns(), verification_records=UnreadableRecords(),
        policy="server-policy", task_root=tmp_path / "tasks",
        verification_root=tmp_path / "verification",
    )
    snapshot = {
        "run_id": "run-1", "project_id": "project-1", "plan_id": "plan-1",
        "head_revision": "head", "selected_case_ids": ["case-1"],
        "attempt_number": 1, "actor": "operator", "diff_id": "diff-1",
        "case_fingerprints": {"case-1": {"sha256": "x"}},
    }
    digest = service.repository.save_snapshot("project-1", "plan-1", "task-1", snapshot)
    queued = _task(snapshot_digest=digest)
    service.repository.commit_task(queued)
    claimed = replace(queued, status="claimed", worker_id="worker-1",
                      lease_epoch=1, task_version=2)
    service.repository.update_task(claimed, expected_version=1)

    service._execute(claimed)

    result = service.get_task("project-1", "plan-1", "task-1")
    assert result.status == "needs_attention"
    assert result.quarantine_reason
    assert any("P5 Run state could not be verified" in item for item in result.diagnostics)


def test_explicit_missing_p5_run_marks_pre_run_failure_failed(tmp_path):
    from api_discovery.verification.repository import VerificationRecordNotFoundError

    class FailingRuns:
        def execute(self, **kwargs):
            raise RuntimeError("failed before P5 Run creation")

    class MissingRecords:
        def load_run(self, run_id):
            raise VerificationRecordNotFoundError("not found")

    service = DurableRegressionExecutionService(
        plans=_Plans(), verification_runs=FailingRuns(), verification_records=MissingRecords(),
        policy="server-policy", task_root=tmp_path / "tasks",
        verification_root=tmp_path / "verification",
    )
    snapshot = {
        "run_id": "run-1", "project_id": "project-1", "plan_id": "plan-1",
        "head_revision": "head", "selected_case_ids": ["case-1"],
        "attempt_number": 1, "actor": "operator", "diff_id": "diff-1",
        "case_fingerprints": {"case-1": {"sha256": "x"}},
    }
    digest = service.repository.save_snapshot("project-1", "plan-1", "task-1", snapshot)
    queued = _task(snapshot_digest=digest)
    service.repository.commit_task(queued)
    claimed = replace(queued, status="claimed", worker_id="worker-1",
                      lease_epoch=1, task_version=2)
    service.repository.update_task(claimed, expected_version=1)

    service._execute(claimed)

    result = service.get_task("project-1", "plan-1", "task-1")
    assert result.status == "failed"
    assert result.quarantine_reason is None
    assert any("P5 Run was not found" in item for item in result.diagnostics)


class _ExecutorAbsent:
    def __init__(self, result=True):
        self.result = result
        self.calls = []

    def verify_absent(self, *, run_id, snapshot):
        self.calls.append((run_id, snapshot["task_id"]))
        return self.result


class _RunLookup:
    def __init__(self, run=None, error=None):
        self.run = run
        self.error = error

    def load_run(self, run_id):
        if self.error:
            raise self.error
        return self.run

    def list_plan_runs(self, project_id, plan_id):
        return ()


def _quarantined_service(tmp_path, *, run=None, run_error=None, adapter=None, token="operator-secret"):
    records = _RunLookup(run=run, error=run_error)
    service = DurableRegressionExecutionService(
        plans=_Plans(), verification_runs=_Runs(), verification_records=records,
        policy="server-policy", task_root=tmp_path / "tasks",
        verification_root=tmp_path / "verification", operator_token=token,
        executor_recovery=adapter,
    )
    snapshot = {
        "schema_version": 1, "project_id": "project-1", "plan_id": "plan-1",
        "task_id": "task-1", "run_id": "run-1", "attempt_number": 1,
        "diff_id": "diff-1", "base_revision": "base", "head_revision": "head",
        "selected_case_ids": ["case-1"],
        "case_fingerprints": {"case-1": {"updated_at": "x", "sha256": "y"}},
        "selection_fingerprint": "f" * 64, "actor": "operator",
    }
    digest = service.repository.save_snapshot("project-1", "plan-1", "task-1", snapshot)
    queued = _task(snapshot_digest=digest)
    service.repository.commit_task(queued)
    claimed = replace(queued, status="claimed", worker_id="worker-1",
                      lease_epoch=1, task_version=2)
    service.repository.update_task(claimed, expected_version=1)
    running = replace(claimed, status="running", task_version=3)
    service.repository.update_task(running, expected_version=2)
    quarantined = replace(
        running, status="needs_attention", quarantine_reason="executor state unknown",
        diagnostics=("test quarantine",), task_version=4,
    )
    service.repository.update_task(quarantined, expected_version=3)
    return service, quarantined


def test_operator_quarantine_release_requires_authorization_and_executor_verification(tmp_path):
    service, task = _quarantined_service(tmp_path, adapter=None)
    args = dict(
        project_id="project-1", plan_id="plan-1", task_id="task-1",
        operator="alice", reason="Reviewed host and run ownership records",
        operator_resolution_id="resolution-1", expected_task_version=task.task_version,
    )
    with pytest.raises(PermissionError):
        service.revalidate_quarantined_task(**args, token="wrong-token")
    with pytest.raises(ExecutionTaskConflict, match="not configured"):
        service.revalidate_quarantined_task(**args, token="operator-secret")
    assert service.get_task("project-1", "plan-1", "task-1").status == "needs_attention"


def test_operator_quarantine_release_rejects_active_run_and_unverified_executor(tmp_path):
    from types import SimpleNamespace
    active_adapter = _ExecutorAbsent(True)
    service, task = _quarantined_service(
        tmp_path / "active", run=SimpleNamespace(status="running"), adapter=active_adapter
    )
    args = dict(
        project_id="project-1", plan_id="plan-1", task_id="task-1",
        operator="alice", reason="Manual review", operator_resolution_id="resolution-active",
        expected_task_version=task.task_version, token="operator-secret",
    )
    with pytest.raises(ExecutionTaskConflict, match="still active"):
        service.revalidate_quarantined_task(**args)
    assert not active_adapter.calls

    uncertain_adapter = _ExecutorAbsent(False)
    service2, task2 = _quarantined_service(
        tmp_path / "uncertain", run=SimpleNamespace(status="completed"), adapter=uncertain_adapter
    )
    args2 = {**args, "expected_task_version": task2.task_version,
             "operator_resolution_id": "resolution-uncertain"}
    with pytest.raises(ExecutionTaskConflict, match="may still exist"):
        service2.revalidate_quarantined_task(**args2)
    assert service2.get_task("project-1", "plan-1", "task-1").status == "needs_attention"


def test_operator_quarantine_release_records_audit_and_maps_natural_terminal_run(tmp_path):
    from types import SimpleNamespace
    adapter = _ExecutorAbsent(True)
    service, task = _quarantined_service(
        tmp_path, run=SimpleNamespace(status="failed"), adapter=adapter
    )
    args = dict(
        project_id="project-1", plan_id="plan-1", task_id="task-1",
        operator="alice", reason="Verified executor absence and terminal P5 Run",
        operator_resolution_id="resolution-success",
        expected_task_version=task.task_version, token="operator-secret",
    )
    resolved = service.revalidate_quarantined_task(**args)
    assert resolved.status == "completed"
    assert resolved.quarantine_reason == "executor state unknown"
    assert resolved.operator_resolution_id == "resolution-success"
    assert resolved.operator_resolved_by == "alice"
    assert resolved.operator_resolution_reason == args["reason"]
    assert resolved.operator_resolved_at
    assert adapter.calls == [("run-1", "task-1")]
    assert service.revalidate_quarantined_task(**args) == resolved


def test_operator_quarantine_release_maps_missing_run_to_interrupted_not_failed(tmp_path):
    from api_discovery.verification.repository import VerificationRecordNotFoundError
    adapter = _ExecutorAbsent(True)
    service, task = _quarantined_service(
        tmp_path, run_error=VerificationRecordNotFoundError("not found"), adapter=adapter
    )
    resolved = service.revalidate_quarantined_task(
        "project-1", "plan-1", "task-1", operator="alice",
        reason="Verified no owned executor resources remain",
        operator_resolution_id="resolution-missing", expected_task_version=task.task_version,
        token="operator-secret",
    )
    assert resolved.status == "interrupted"
    assert resolved.quarantine_reason == "executor state unknown"


def test_repository_rejects_direct_quarantine_release_without_service_capability(tmp_path):
    service, task = _quarantined_service(
        tmp_path, run=SimpleNamespace(status="failed"), adapter=_ExecutorAbsent(True)
    )
    forged = replace(
        task, status="completed", operator_resolution_id="forged-resolution",
        operator_resolved_by="forged", operator_resolution_reason="fabricated",
        operator_resolved_at=datetime.now(timezone.utc).isoformat(),
        quarantine_reason=None, task_version=task.task_version + 1,
    )
    with pytest.raises(ExecutionTaskConflict, match="owning service capability"):
        service.repository.update_task(forged, expected_version=task.task_version)
    assert service.get_task("project-1", "plan-1", "task-1").status == "needs_attention"


def test_commit_task_rejects_prepopulated_operator_audit_fields(tmp_path):
    repo = JsonExecutionTaskRepository(tmp_path / "tasks")
    digest = repo.save_snapshot("project-1", "plan-1", "task-1", {"revision": "abc"})
    forged = _task(
        snapshot_digest=digest, operator_resolution_id="preloaded",
        operator_resolved_by="fake", operator_resolution_reason="fake reason",
        operator_resolved_at=datetime.now(timezone.utc).isoformat(),
    )
    with pytest.raises(ExecutionTaskConflict, match="pre-populate"):
        repo.commit_task(forged)


def test_operator_quarantine_release_rejects_none_run_lookup(tmp_path):
    adapter = _ExecutorAbsent(True)
    service, task = _quarantined_service(tmp_path, run=None, adapter=adapter)
    with pytest.raises(ExecutionTaskConflict, match="cannot be verified"):
        service.revalidate_quarantined_task(
            "project-1", "plan-1", "task-1", operator="alice",
            reason="Review attempted with missing lookup result",
            operator_resolution_id="resolution-none", expected_task_version=task.task_version,
            token="operator-secret",
        )
    assert service.get_task("project-1", "plan-1", "task-1").status == "needs_attention"
    assert adapter.calls == []


@pytest.mark.parametrize("bad_token", [123, "令牌", ""])
def test_operator_token_configuration_rejects_invalid_values(tmp_path, bad_token):
    with pytest.raises(ValueError, match="operator_token"):
        DurableRegressionExecutionService(
            plans=_Plans(), verification_runs=_Runs(), verification_records=_Records(),
            policy="server-policy", task_root=tmp_path / "tasks",
            verification_root=tmp_path / "verification", operator_token=bad_token,
        )


def test_operator_non_ascii_token_input_is_permission_denied(tmp_path):
    service, task = _quarantined_service(
        tmp_path, run=SimpleNamespace(status="failed"), adapter=_ExecutorAbsent(True)
    )
    with pytest.raises(PermissionError):
        service.revalidate_quarantined_task(
            "project-1", "plan-1", "task-1", operator="alice", reason="review",
            operator_resolution_id="resolution-nonascii", expected_task_version=task.task_version,
            token="令牌",
        )


@pytest.mark.parametrize("field,value", [
    ("operator", "alice\nforged"),
    ("operator", "alice\tforged"),
    ("operator", "alice\rforged"),
    ("reason", "line one\nline two"),
    ("reason", "line one\tline two"),
    ("reason", "line one\rline two"),
])
def test_operator_resolution_rejects_control_characters(tmp_path, field, value):
    service, task = _quarantined_service(
        tmp_path, run=SimpleNamespace(status="failed"), adapter=_ExecutorAbsent(True)
    )
    args = dict(
        project_id="project-1", plan_id="plan-1", task_id="task-1",
        operator="alice", reason="review", operator_resolution_id="resolution-control",
        expected_task_version=task.task_version, token="operator-secret",
    )
    args[field] = value
    with pytest.raises(ExecutionTaskError):
        service.revalidate_quarantined_task(**args)
    assert service.get_task("project-1", "plan-1", "task-1").status == "needs_attention"


def test_execution_task_model_rejects_malformed_operator_audit_fields():
    with pytest.raises(ExecutionTaskError, match="complete"):
        _task(operator_resolution_id="resolution-only")
    with pytest.raises(ExecutionTaskError, match="operator_resolved_by"):
        _task(
            operator_resolution_id="resolution-1", operator_resolved_by="alice\nadmin",
            operator_resolution_reason="review",
            operator_resolved_at=datetime.now(timezone.utc).isoformat(),
        )


def test_operator_resolution_audit_survives_fresh_repository_reload(tmp_path):
    adapter = _ExecutorAbsent(True)
    service, task = _quarantined_service(
        tmp_path, run=SimpleNamespace(status="failed"), adapter=adapter
    )
    resolved = service.revalidate_quarantined_task(
        "project-1", "plan-1", "task-1", operator="alice",
        reason="Verified executor absence and terminal P5 Run",
        operator_resolution_id="resolution-persisted", expected_task_version=task.task_version,
        token="operator-secret",
    )
    fresh = JsonExecutionTaskRepository(tmp_path / "tasks").load_task(
        "project-1", "plan-1", "task-1"
    )
    assert fresh == resolved
    assert fresh.operator_resolution_id == "resolution-persisted"

@pytest.mark.parametrize("changes", [
    {"status": "claimed"},
    {"status": "running"},
    {"status": "completed"},
    {"status": "failed"},
    {"status": "interrupted"},
    {"status": "needs_attention"},
    {"worker_id": "worker-1"},
    {"lease_epoch": 1},
    {"task_version": 2},
])
def test_commit_task_rejects_non_initial_task_state(tmp_path, changes):
    repo = JsonExecutionTaskRepository(tmp_path / "tasks")
    digest = repo.save_snapshot("project-1", "plan-1", "task-1", {"revision": "abc"})
    candidate = replace(_task(snapshot_digest=digest), **changes)

    with pytest.raises(ExecutionTaskConflict, match="must start queued"):
        repo.commit_task(candidate)

    assert repo.list_tasks("project-1", "plan-1") == ()


@pytest.mark.parametrize("timestamp", [
    "2026-01-01",
    "2026-01-01T00:00:00",
    "2026-01-01T00:00:00+08:00",
])
def test_execution_task_requires_timezone_aware_utc_resolution_timestamp(timestamp):
    with pytest.raises(ExecutionTaskError, match="timezone-aware UTC"):
        _task(
            operator_resolution_id="resolution-1",
            operator_resolved_by="alice",
            operator_resolution_reason="review",
            operator_resolved_at=timestamp,
        )


def test_execution_task_accepts_utc_resolution_timestamp():
    task = _task(
        operator_resolution_id="resolution-1",
        operator_resolved_by="alice",
        operator_resolution_reason="review",
        operator_resolved_at="2026-01-01T00:00:00+00:00",
    )
    assert task.operator_resolved_at == "2026-01-01T00:00:00+00:00"

@pytest.mark.parametrize("field,value", [
    ("lease_epoch", False),
    ("task_version", True),
])
def test_execution_task_rejects_boolean_version_counters(field, value):
    with pytest.raises(ExecutionTaskError):
        _task(**{field: value})


def test_operator_resolution_persists_prepared_intent_commit_marker_and_append_only_event(tmp_path):
    service, task = _quarantined_service(
        tmp_path, run=SimpleNamespace(status="failed"), adapter=_ExecutorAbsent(True)
    )
    resolved = service.revalidate_quarantined_task(
        "project-1", "plan-1", "task-1", operator="alice",
        reason="Verified executor absence", operator_resolution_id="resolution-ledger",
        expected_task_version=task.task_version, token="operator-secret",
    )
    repo = JsonExecutionTaskRepository(tmp_path / "tasks")
    intent = repo.load_operator_resolution_intent("project-1", "plan-1", "resolution-ledger")
    events = repo.list_operator_resolution_events("project-1", "plan-1")
    committed = repo._read_immutable_json(
        repo._operator_resolution_path("project-1", "plan-1", "committed", "resolution-ledger")
    )
    assert resolved.quarantine_reason == "executor state unknown"
    assert resolved.operator_resolution_protocol_version == 1
    assert intent["original_quarantine_reason"] == "executor state unknown"
    assert intent["from_task_version"] == task.task_version
    assert intent["to_task_version"] == task.task_version + 1
    assert committed["intent_digest"]
    assert len(events) == 1
    assert events[0]["event_type"] == "operator_resolution_committed"
    assert events[0]["event_id"] == "resolution-ledger"
    assert events[0]["intent_digest"] == committed["intent_digest"]


def test_operator_resolution_prepared_intent_alone_never_releases_quarantine(tmp_path, monkeypatch):
    service, task = _quarantined_service(
        tmp_path, run=SimpleNamespace(status="failed"), adapter=_ExecutorAbsent(True)
    )
    original_update = service.repository.update_task

    def fail_before_task_commit(*args, **kwargs):
        raise OSError("simulated crash before task commit")

    monkeypatch.setattr(service.repository, "update_task", fail_before_task_commit)
    with pytest.raises(OSError, match="simulated crash"):
        service.revalidate_quarantined_task(
            "project-1", "plan-1", "task-1", operator="alice",
            reason="Prepared but not committed", operator_resolution_id="resolution-prepared",
            expected_task_version=task.task_version, token="operator-secret",
        )
    current = service.get_task("project-1", "plan-1", "task-1")
    assert current.status == "needs_attention"
    report = JsonExecutionTaskRepository(tmp_path / "tasks").recover_operator_resolutions(
        "project-1", "plan-1"
    )
    assert report["pending"] == ["resolution-prepared"]
    assert report["completed"] == []
    assert JsonExecutionTaskRepository(tmp_path / "tasks").list_operator_resolution_events(
        "project-1", "plan-1"
    ) == ()


def test_operator_resolution_recovery_rebuilds_event_after_task_commit(tmp_path, monkeypatch):
    service, task = _quarantined_service(
        tmp_path, run=SimpleNamespace(status="failed"), adapter=_ExecutorAbsent(True)
    )

    def fail_event(intent):
        raise OSError("simulated crash before event append")

    monkeypatch.setattr(service.repository, "append_operator_resolution_event", fail_event)
    with pytest.raises(OSError, match="before event append"):
        service.revalidate_quarantined_task(
            "project-1", "plan-1", "task-1", operator="alice",
            reason="Committed before crash", operator_resolution_id="resolution-recover",
            expected_task_version=task.task_version, token="operator-secret",
        )
    current = service.get_task("project-1", "plan-1", "task-1")
    assert current.status == "completed"
    assert current.quarantine_reason == "executor state unknown"
    fresh = JsonExecutionTaskRepository(tmp_path / "tasks")
    report = fresh.recover_operator_resolutions("project-1", "plan-1")
    assert report["completed"] == ["resolution-recover"]
    assert len(fresh.list_operator_resolution_events("project-1", "plan-1")) == 1
    assert fresh.recover_operator_resolutions("project-1", "plan-1")["completed"] == [
        "resolution-recover"
    ]
    assert len(fresh.list_operator_resolution_events("project-1", "plan-1")) == 1


def test_operator_resolution_replay_requires_original_task_version_and_exact_identity(tmp_path):
    service, task = _quarantined_service(
        tmp_path, run=SimpleNamespace(status="failed"), adapter=_ExecutorAbsent(True)
    )
    args = dict(
        project_id="project-1", plan_id="plan-1", task_id="task-1",
        operator="alice", reason="Exact replay", operator_resolution_id="resolution-replay",
        expected_task_version=task.task_version, token="operator-secret",
    )
    first = service.revalidate_quarantined_task(**args)
    assert service.revalidate_quarantined_task(**args) == first
    with pytest.raises(ExecutionTaskConflict, match="different details"):
        service.revalidate_quarantined_task(**{**args, "reason": "different"})
    with pytest.raises(ExecutionTaskConflict, match="original task version"):
        service.revalidate_quarantined_task(
            **{**args, "expected_task_version": task.task_version + 1}
        )


def test_operator_resolution_adapter_runs_outside_plan_lock(tmp_path):
    service = None
    acquired = []

    class LockCheckingAdapter:
        def verify_absent(self, *, run_id, snapshot):
            result = threading.Event()

            def acquire_plan_lock():
                with service.repository.plan_lock("project-1", "plan-1"):
                    result.set()

            contender = threading.Thread(target=acquire_plan_lock, daemon=True)
            contender.start()
            acquired.append(result.wait(1))
            contender.join(1)
            return acquired[-1] is True

    service, task = _quarantined_service(
        tmp_path, run=SimpleNamespace(status="failed"), adapter=LockCheckingAdapter()
    )
    resolved = service.revalidate_quarantined_task(
        "project-1", "plan-1", "task-1", operator="alice",
        reason="Lock boundary check", operator_resolution_id="resolution-lock",
        expected_task_version=task.task_version, token="operator-secret",
    )
    assert acquired == [True]
    assert resolved.status == "completed"


def test_operator_resolution_adapter_timeout_fails_closed(tmp_path):
    class SlowAdapter:
        def verify_absent(self, *, run_id, snapshot):
            time.sleep(0.2)
            return True

    service, task = _quarantined_service(
        tmp_path, run=SimpleNamespace(status="failed"), adapter=SlowAdapter()
    )
    service.executor_recovery_timeout_seconds = 0.01
    with pytest.raises(ExecutionTaskConflict, match="timed out"):
        service.revalidate_quarantined_task(
            "project-1", "plan-1", "task-1", operator="alice",
            reason="Adapter timeout", operator_resolution_id="resolution-timeout",
            expected_task_version=task.task_version, token="operator-secret",
        )
    assert service.get_task("project-1", "plan-1", "task-1").status == "needs_attention"
    assert service.repository.list_operator_resolution_intents("project-1", "plan-1") == ()


def test_operator_resolution_plan_change_during_adapter_check_fails_closed(tmp_path):
    class MutablePlans:
        selection_fingerprint = "f" * 64

        def get(self, project_id, plan_id):
            return {
                "status": "ready", "selection_fingerprint": self.selection_fingerprint,
                "plan_id": plan_id, "project_id": project_id,
            }

    plans = MutablePlans()

    class MutatingAdapter:
        def verify_absent(self, *, run_id, snapshot):
            plans.selection_fingerprint = "e" * 64
            return True

    service, task = _quarantined_service(
        tmp_path, run=SimpleNamespace(status="failed"), adapter=MutatingAdapter()
    )
    service.plans = plans
    with pytest.raises(ExecutionTaskConflict, match="plan changed"):
        service.revalidate_quarantined_task(
            "project-1", "plan-1", "task-1", operator="alice",
            reason="Stale plan", operator_resolution_id="resolution-stale-plan",
            expected_task_version=task.task_version, token="operator-secret",
        )
    assert service.get_task("project-1", "plan-1", "task-1").status == "needs_attention"
    assert service.repository.list_operator_resolution_intents("project-1", "plan-1") == ()


def test_operator_resolution_intent_and_event_are_immutable(tmp_path):
    service, task = _quarantined_service(
        tmp_path, run=SimpleNamespace(status="failed"), adapter=_ExecutorAbsent(True)
    )
    service.revalidate_quarantined_task(
        "project-1", "plan-1", "task-1", operator="alice",
        reason="Immutable audit", operator_resolution_id="resolution-immutable",
        expected_task_version=task.task_version, token="operator-secret",
    )
    intent = service.repository.load_operator_resolution_intent(
        "project-1", "plan-1", "resolution-immutable"
    )
    changed = {**intent, "reason": "rewritten"}
    with pytest.raises(ExecutionTaskConflict, match="immutable"):
        service.repository.save_operator_resolution_intent(changed)
    with pytest.raises(ExecutionTaskConflict, match="immutable"):
        service.repository.append_operator_resolution_event(changed)


def test_operator_resolution_integrity_mismatch_requarantines_task(tmp_path):
    service, task = _quarantined_service(
        tmp_path, run=SimpleNamespace(status="failed"), adapter=_ExecutorAbsent(True)
    )
    service.revalidate_quarantined_task(
        "project-1", "plan-1", "task-1", operator="alice",
        reason="Audit integrity", operator_resolution_id="resolution-integrity",
        expected_task_version=task.task_version, token="operator-secret",
    )
    intent_path = service.repository._operator_resolution_path(
        "project-1", "plan-1", "intents", "resolution-integrity"
    )
    payload = json.loads(intent_path.read_text(encoding="utf-8"))
    payload["reason"] = "tampered"
    intent_path.write_text(json.dumps(payload), encoding="utf-8")
    fresh = JsonExecutionTaskRepository(tmp_path / "tasks")
    report = fresh.recover_operator_resolutions("project-1", "plan-1")
    quarantined = fresh.load_task("project-1", "plan-1", "task-1")
    assert report["conflicts"]
    assert quarantined.status == "needs_attention"
    assert quarantined.quarantine_reason == "executor state unknown"

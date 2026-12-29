"""Single-process durable task coordinator for regression-plan execution."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import re
from pathlib import Path
import threading
import time
from uuid import uuid4
from typing import Any

from .execution_tasks import (
    ExecutionTask, ExecutionTaskConflict, ExecutionTaskError,
    JsonExecutionTaskRepository, _digest, _utcnow,
)
from .repository import VerificationRecordNotFoundError


class DurableExecutionServiceError(RuntimeError):
    pass


class DurableRegressionExecutionService:
    """Bounded local worker with durable acceptance and fail-closed restart behavior.

    A process-lifetime OS lock is the ownership authority. This first slice does
    not attempt unsafe orphan takeover: claimed/running tasks from a prior owner
    are quarantined until an executor-specific recovery adapter is installed.
    """

    def __init__(self, *, plans, verification_runs, verification_records, policy,
                 task_root: Path | str, verification_root: Path | str,
                 worker_count: int = 1, operator_token: str | None = None,
                 executor_recovery=None, executor_recovery_timeout_seconds: float = 15.0):
        if not isinstance(worker_count, int) or isinstance(worker_count, bool) or not 1 <= worker_count <= 4:
            raise ValueError("worker_count must be between 1 and 4")
        self.plans = plans
        self.verification_runs = verification_runs
        self.verification_records = verification_records
        self.policy = policy
        self.repository = JsonExecutionTaskRepository(task_root)
        self.verification_root = Path(verification_root)
        self.worker_count = worker_count
        if operator_token is not None and (
            not isinstance(operator_token, str) or not operator_token or not operator_token.isascii()
        ):
            raise ValueError("operator_token must be a non-empty ASCII string")
        self.operator_token = operator_token
        # Trusted server-side adapter; browser/operator input can never select
        # a PID, container, command or cleanup target.
        self.executor_recovery = executor_recovery
        if (not isinstance(executor_recovery_timeout_seconds, (int, float))
                or isinstance(executor_recovery_timeout_seconds, bool)
                or executor_recovery_timeout_seconds <= 0):
            raise ValueError("executor_recovery_timeout_seconds must be positive")
        self.executor_recovery_timeout_seconds = float(executor_recovery_timeout_seconds)
        self._operator_resolution_recovery_report: list[dict[str, Any]] = []
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._worker_start_gate = threading.Event()
        self._threads: list[threading.Thread] = []
        self._owner_fd: int | None = None
        self._fatal = False
        self._stopping = False
        self._reaper_started = False
        self._lifecycle_lock = threading.RLock()
        self._worker_id = uuid4().hex

    @property
    def fatal(self) -> bool:
        return self._fatal

    def start(self) -> None:
        # Hold the lifecycle lock for the complete startup transaction. stop()
        # must not return while startup can still acquire ownership or publish
        # worker threads after the stop request.
        with self._lifecycle_lock:
            if self._stopping:
                raise DurableExecutionServiceError("durable execution service is stopping")
            if self._owner_fd is not None:
                return
            self.verification_root.mkdir(parents=True, exist_ok=True)
            lock_path = self.verification_root / ".qe-service-owner.lock"
            if lock_path.is_symlink():
                raise DurableExecutionServiceError("service owner lock must not be a symlink")
            fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
            try:
                if os.name == "nt":
                    import msvcrt
                    if os.fstat(fd).st_size == 0:
                        os.write(fd, b"\0")
                    os.lseek(fd, 0, os.SEEK_SET)
                    try:
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    except OSError as exc:
                        raise DurableExecutionServiceError("another service owns this data directory") from exc
                else:
                    import fcntl
                    try:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except OSError as exc:
                        raise DurableExecutionServiceError("another service owns this data directory") from exc
                self._owner_fd = fd
            except Exception:
                os.close(fd)
                raise

            # Reconcile committed operator-resolution intents before startup
            # quarantine scanning. A prepared intent alone never releases a task.
            try:
                self._operator_resolution_recovery_report = []
                for project_dir in self.repository.root.iterdir() if self.repository.root.exists() else ():
                    if not project_dir.is_dir() or project_dir.is_symlink():
                        continue
                    for plan_dir in project_dir.iterdir():
                        if not plan_dir.is_dir() or plan_dir.is_symlink():
                            continue
                        report = self.repository.recover_operator_resolutions(
                            project_dir.name, plan_dir.name
                        )
                        if any(report.values()):
                            self._operator_resolution_recovery_report.append({
                                "project_id": project_dir.name,
                                "plan_id": plan_dir.name,
                                **report,
                            })
                # Conservative recovery: never replay a claimed/running attempt without
                # a verified executor adapter. Keep it quarantined for operator review.
                for project_dir in self.repository.root.iterdir() if self.repository.root.exists() else ():
                    if not project_dir.is_dir() or project_dir.is_symlink():
                        continue
                    for plan_dir in project_dir.iterdir():
                        if not plan_dir.is_dir() or plan_dir.is_symlink():
                            continue
                        for task in self.repository.list_tasks(project_dir.name, plan_dir.name):
                            if task.status in {"claimed", "running"}:
                                updated = replace(
                                    task, status="needs_attention",
                                    quarantine_reason="Previous service owner ended; executor cleanup has not been verified",
                                    diagnostics=task.diagnostics + ("startup recovery requires executor ownership verification",),
                                    updated_at=_utcnow(), task_version=task.task_version + 1,
                                )
                                self.repository.update_task(updated, expected_version=task.task_version)
            except Exception:
                self._release_owner()
                raise

            self._stop.clear()
            self._stopping = False
            self._reaper_started = False
            self._worker_start_gate.clear()
            started_threads: list[threading.Thread] = []
            try:
                for index in range(self.worker_count):
                    thread = threading.Thread(
                        target=self._worker, name=f"qe-task-worker-{index+1}", daemon=True
                    )
                    thread.start()
                    started_threads.append(thread)
                    self._threads.append(thread)
            except Exception:
                # Workers remain behind the gate until the entire pool starts.
                # On failure, stop first and then release the gate. A rollback
                # reaper joins outside _lifecycle_lock, so a worker's fatal
                # notification can never deadlock against startup cleanup.
                self._stopping = True
                self._stop.set()
                self._wake.set()
                self._worker_start_gate.set()
                self._reaper_started = True
                try:
                    threading.Thread(
                        target=self._reap_workers,
                        name="qe-task-worker-startup-reaper",
                        daemon=True,
                    ).start()
                except Exception:
                    # Last-resort synchronous rollback: temporarily release
                    # the lifecycle lock before joining, then reacquire it so
                    # the surrounding startup transaction exits consistently.
                    # stop() may race here, but both paths join the same
                    # workers and _release_owner() is idempotent.
                    self._reaper_started = False
                    self._lifecycle_lock.release()
                    try:
                        for started in started_threads:
                            started.join()
                    finally:
                        self._lifecycle_lock.acquire()
                    self._threads.clear()
                    self._release_owner()
                raise
            self._worker_start_gate.set()
            self._wake.set()

    def stop(self, grace_seconds: float = 10.0) -> None:
        with self._lifecycle_lock:
            self._stopping = True
            self._stop.set()
            self._wake.set()
        deadline = time.monotonic() + max(0.0, grace_seconds)
        for thread in tuple(self._threads):
            thread.join(max(0.0, deadline - time.monotonic()))
        if any(thread.is_alive() for thread in self._threads):
            # A timed-out stop remains closed to new work. A reaper owns final
            # lock release after every in-flight worker has actually exited.
            with self._lifecycle_lock:
                if not self._reaper_started:
                    self._reaper_started = True
                    threading.Thread(
                        target=self._reap_workers, name="qe-task-worker-reaper", daemon=True
                    ).start()
            return
        with self._lifecycle_lock:
            self._threads.clear()
            self._release_owner()

    def _reap_workers(self) -> None:
        for thread in tuple(self._threads):
            thread.join()
        with self._lifecycle_lock:
            self._threads.clear()
            self._release_owner()

    def _release_owner(self) -> None:
        fd, self._owner_fd = self._owner_fd, None
        if fd is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def enqueue(self, project_id: str, plan_id: str, actor: str, idempotency_key: str,
                *, operation: str = "start") -> ExecutionTask:
        # Serialize admission and the durable task commit against stop(). Holding
        # this lock through commit ensures stop cannot release ownership while an
        # already-admitted enqueue is still capable of publishing a task.
        with self._lifecycle_lock:
            if self._owner_fd is None or self._fatal or self._stopping or self._stop.is_set():
                raise DurableExecutionServiceError("durable execution service is not accepting work")
            return self._enqueue_locked(
                project_id, plan_id, actor, idempotency_key, operation=operation
            )

    def _enqueue_locked(self, project_id: str, plan_id: str, actor: str, idempotency_key: str,
                        *, operation: str = "start") -> ExecutionTask:
        if self._owner_fd is None or self._fatal or self._stopping or self._stop.is_set():
            raise DurableExecutionServiceError("durable execution service is not accepting work")
        if operation not in {"start", "retry"}:
            raise ExecutionTaskError("unsupported operation")
        if not isinstance(actor, str) or not actor.strip():
            raise ExecutionTaskError("actor must not be empty")
        actor = actor.strip()
        if not isinstance(idempotency_key, str) or not idempotency_key.strip():
            raise ExecutionTaskError("Idempotency-Key is required")
        with self.repository.plan_lock(project_id, plan_id):
            existing = self.repository.find_idempotent(project_id, plan_id, actor, operation, idempotency_key)
            plan = self.plans.get(project_id, plan_id)
            if existing:
                snapshot = self.repository.load_snapshot(project_id, plan_id, existing.task_id, existing.snapshot_digest)
                request_fp = _digest({"operation": operation, "plan_id": plan_id,
                                      "selection_fingerprint": snapshot["selection_fingerprint"]})
                if request_fp != existing.request_fingerprint:
                    raise ExecutionTaskConflict("idempotency key was reused with a different request")
                return existing
            if plan["status"] != "ready":
                raise ExecutionTaskConflict("regression plan is stale or not ready")
            tasks = self.repository.list_tasks(project_id, plan_id)
            if any(t.status in {"queued", "claimed", "running", "needs_attention"} for t in tasks):
                raise ExecutionTaskConflict("plan has an active task or quarantine")
            previous = self.verification_records.list_plan_runs(project_id, plan_id)
            if any(run.status in {"queued", "running"} for run in previous):
                raise ExecutionTaskConflict("plan already has an active P5 Run")
            attempt = max(
                [t.attempt_number for t in tasks]
                + [run.attempt_number or 0 for run in previous]
                + [0]
            ) + 1
            task_id = "task-" + uuid4().hex
            run_id = "run-" + uuid4().hex
            snapshot = {
                "schema_version": 1, "project_id": project_id, "plan_id": plan_id,
                "task_id": task_id, "run_id": run_id, "attempt_number": attempt,
                "diff_id": plan["diff_id"], "base_revision": plan["base_revision"],
                "head_revision": plan["head_revision"],
                "selected_case_ids": list(plan["selected_case_ids"]),
                "case_fingerprints": plan["case_fingerprints"],
                "selection_fingerprint": plan["selection_fingerprint"],
                "actor": actor, "created_at": _utcnow(),
                "executor_profile": {"kind": "configured-p5", "policy_id": "server-configured"},
            }
            snapshot_digest = self.repository.save_snapshot(project_id, plan_id, task_id, snapshot)
            request_fp = _digest({"operation": operation, "plan_id": plan_id,
                                  "selection_fingerprint": snapshot["selection_fingerprint"]})
            task = ExecutionTask(
                task_id=task_id, project_id=project_id, plan_id=plan_id,
                run_id=run_id, attempt_number=attempt, status="queued",
                snapshot_digest=snapshot_digest, idempotency_key=idempotency_key,
                operation=operation, request_fingerprint=request_fp, actor=actor,
                created_at=_utcnow(), updated_at=_utcnow(),
            )
            # This atomic task-state write is the only durable enqueue commit.
            self.repository.commit_task(task)
        self._wake.set()
        return task

    def _load_operator_run_state(self, run_id: str):
        run = None
        missing = False
        try:
            run = self.verification_records.load_run(run_id)
        except VerificationRecordNotFoundError:
            missing = True
        except Exception as exc:
            raise ExecutionTaskConflict(
                "P5 Run state cannot be verified; quarantine retained"
            ) from exc
        if run is None and not missing:
            raise ExecutionTaskConflict(
                "P5 Run state cannot be verified; quarantine retained"
            )
        if run is not None and run.status in {"queued", "running"}:
            raise ExecutionTaskConflict("P5 Run is still active; quarantine retained")
        if run is not None and run.status not in {
            "completed", "failed", "timed_out", "cancelled", "error"
        }:
            raise ExecutionTaskConflict("P5 Run has an unknown state; quarantine retained")
        return run, missing

    def _verify_executor_absent(self, *, run_id: str, snapshot: dict) -> None:
        if self.executor_recovery is None:
            raise ExecutionTaskConflict(
                "trusted executor absence verification is not configured"
            )
        completed = threading.Event()
        outcome: dict[str, Any] = {}

        def invoke():
            try:
                outcome["value"] = self.executor_recovery.verify_absent(
                    run_id=run_id, snapshot=snapshot
                )
            except BaseException as exc:
                outcome["error"] = exc
            finally:
                completed.set()

        worker = threading.Thread(
            target=invoke, name="qe-executor-recovery-check", daemon=True
        )
        try:
            worker.start()
        except Exception as exc:
            raise ExecutionTaskConflict(
                "executor absence verification could not start; quarantine retained"
            ) from exc
        if not completed.wait(self.executor_recovery_timeout_seconds):
            raise ExecutionTaskConflict(
                "executor absence verification timed out; quarantine retained"
            )
        if "error" in outcome:
            raise ExecutionTaskConflict(
                "executor absence could not be verified; quarantine retained"
            ) from outcome["error"]
        if outcome.get("value") is not True:
            raise ExecutionTaskConflict(
                "executor resources may still exist; quarantine retained"
            )

    def revalidate_quarantined_task(
        self, project_id: str, plan_id: str, task_id: str, *,
        operator: str, reason: str, operator_resolution_id: str,
        expected_task_version: int, token: str,
    ) -> ExecutionTask:
        """Resolve quarantine through prepare -> task commit -> audit event.

        External executor verification is bounded and runs outside repository
        locks. A prepared intent never releases quarantine; the task transition
        is the commit point. Recovery can rebuild commit markers and events.
        """
        if (not self.operator_token or not isinstance(token, str) or not token.isascii()
                or not hmac.compare_digest(token, self.operator_token)):
            raise PermissionError("operator authorization is required")
        if (not isinstance(operator, str) or not operator.strip() or len(operator.strip()) > 200
                or any(not char.isprintable() for char in operator)):
            raise ExecutionTaskError("operator identity is invalid")
        if (not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 1000
                or any(not char.isprintable() for char in reason)):
            raise ExecutionTaskError("operator resolution reason is required")
        if (not isinstance(operator_resolution_id, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", operator_resolution_id)):
            raise ExecutionTaskError("operator_resolution_id is invalid")
        if not isinstance(expected_task_version, int) or isinstance(expected_task_version, bool):
            raise ExecutionTaskError("expected_task_version is invalid")

        operator = operator.strip()
        reason = reason.strip()
        replay_task = None
        with self.repository.plan_lock(project_id, plan_id):
            task = self.repository.load_task(project_id, plan_id, task_id)
            if task.status in {"completed", "interrupted"} and task.operator_resolution_id == operator_resolution_id:
                if (task.operator_resolved_by != operator
                        or task.operator_resolution_reason != reason):
                    raise ExecutionTaskConflict(
                        "operator_resolution_id was reused with different details"
                    )
                if task.operator_resolution_protocol_version == 1:
                    intent = self.repository.load_operator_resolution_intent(
                        project_id, plan_id, operator_resolution_id
                    )
                    if (intent["from_task_version"] != expected_task_version
                            or intent["task_id"] != task_id):
                        raise ExecutionTaskConflict(
                            "operator_resolution_id replay does not match original task version"
                        )
                    replay_task = task
                else:
                    # Compatibility for records resolved by the legacy metadata-only protocol.
                    return task
            elif task.status != "needs_attention":
                raise ExecutionTaskConflict("task is not quarantined")
            elif task.task_version != expected_task_version:
                raise ExecutionTaskConflict("task version does not match")
            elif task.operator_resolution_protocol_version is not None:
                raise ExecutionTaskConflict(
                    "task has an unresolved prior operator-resolution protocol state"
                )
            if replay_task is None:
                if self.executor_recovery is None:
                    raise ExecutionTaskConflict(
                        "trusted executor absence verification is not configured"
                    )
                snapshot = self.repository.load_snapshot(
                    project_id, plan_id, task_id, task.snapshot_digest
                )
                plan = self.plans.get(project_id, plan_id)
                if (plan.get("status") != "ready"
                        or plan.get("selection_fingerprint") != snapshot.get("selection_fingerprint")):
                    raise ExecutionTaskConflict(
                        "regression plan or selected-case fingerprints are not ready"
                    )
                plan_fingerprint = plan.get("selection_fingerprint")
                original_quarantine_reason = task.quarantine_reason
                original_version = task.task_version
                snapshot_digest = task.snapshot_digest

        if replay_task is not None:
            report = self.repository.recover_operator_resolutions(project_id, plan_id)
            if report["conflicts"]:
                raise ExecutionTaskConflict(
                    "operator resolution audit recovery found an integrity conflict"
                )
            return replay_task

        # P5 Run storage and executor adapters are external to the task lock.
        run, run_missing = self._load_operator_run_state(task.run_id)
        self._verify_executor_absent(run_id=task.run_id, snapshot=snapshot)
        # Re-read P5 state after executor verification; a state change invalidates
        # the evidence used to prepare the resolution.
        final_run, final_run_missing = self._load_operator_run_state(task.run_id)
        if (run_missing != final_run_missing
                or getattr(run, "status", None) != getattr(final_run, "status", None)):
            raise ExecutionTaskConflict(
                "P5 Run state changed during operator verification; quarantine retained"
            )

        with self.repository.plan_lock(project_id, plan_id):
            current = self.repository.load_task(project_id, plan_id, task_id)
            if current.status in {"completed", "interrupted"}:
                if (current.operator_resolution_id == operator_resolution_id
                        and current.operator_resolved_by == operator
                        and current.operator_resolution_reason == reason
                        and current.operator_resolution_protocol_version == 1):
                    # A concurrent identical request may have committed already.
                    if current.task_version != original_version + 1:
                        raise ExecutionTaskConflict("concurrent operator resolution version mismatch")
                    committed = current
                else:
                    raise ExecutionTaskConflict("task was resolved concurrently")
            else:
                committed = None
            if committed is None:
                if (current.status != "needs_attention"
                        or current.task_version != original_version
                        or current.task_version != expected_task_version
                        or current.quarantine_reason != original_quarantine_reason
                        or current.snapshot_digest != snapshot_digest):
                    raise ExecutionTaskConflict(
                        "task changed during operator verification; quarantine retained"
                    )
                current_plan = self.plans.get(project_id, plan_id)
                if (current_plan.get("status") != "ready"
                        or current_plan.get("selection_fingerprint") != plan_fingerprint
                        or current_plan.get("selection_fingerprint") != snapshot.get("selection_fingerprint")):
                    raise ExecutionTaskConflict(
                        "regression plan changed during operator verification; quarantine retained"
                    )

                prepared_at = _utcnow()
                resolved_status = (
                    "interrupted" if run_missing or current.recovery_event_id
                    or current.recovery_operation_id else "completed"
                )
                intent = {
                    "schema_version": 1,
                    "resolution_id": operator_resolution_id,
                    "project_id": project_id,
                    "plan_id": plan_id,
                    "task_id": task_id,
                    "run_id": current.run_id,
                    "operator": operator,
                    "reason": reason,
                    "original_quarantine_reason": original_quarantine_reason,
                    "from_status": "needs_attention",
                    "from_task_version": current.task_version,
                    "to_status": resolved_status,
                    "to_task_version": current.task_version + 1,
                    "snapshot_digest": snapshot_digest,
                    "plan_fingerprint": plan_fingerprint,
                    "p5_run_status": None if run_missing else run.status,
                    "p5_run_missing": run_missing,
                    "executor_absence_verified": True,
                    "prepared_at": prepared_at,
                }
                # Phase 1: immutable prepared intent. A crash here leaves the task
                # quarantined; recovery reports it as pending and never releases it.
                self.repository.save_operator_resolution_intent(intent)
                resolved = replace(
                    current, status=resolved_status,
                    quarantine_reason=original_quarantine_reason,
                    operator_resolution_id=operator_resolution_id,
                    operator_resolved_by=operator,
                    operator_resolution_reason=reason,
                    operator_resolved_at=prepared_at,
                    operator_resolution_protocol_version=1,
                    diagnostics=current.diagnostics + (
                        "quarantine released after operator authorization and verified executor absence",
                    ),
                    task_version=current.task_version + 1, updated_at=prepared_at,
                )
                # Phase 2: authoritative task transition is the commit point.
                committed = self.repository.update_task(
                    resolved, expected_version=current.task_version,
                    _quarantine_release_capability=self.repository._quarantine_release_capability,
                )
            # Phase 3: append-only commit marker and event. If either write fails,
            # startup or exact replay recovery reconstructs it from the intent.
            intent = self.repository.load_operator_resolution_intent(
                project_id, plan_id, operator_resolution_id
            )
            self.repository.mark_operator_resolution_committed(intent)
            self.repository.append_operator_resolution_event(intent)
            return committed

    def get_task(self, project_id: str, plan_id: str, task_id: str) -> ExecutionTask:
        return self.repository.load_task(project_id, plan_id, task_id)

    def list_tasks(self, project_id: str, plan_id: str) -> tuple[ExecutionTask, ...]:
        return self.repository.list_tasks(project_id, plan_id)

    def _claim(self, task: ExecutionTask) -> ExecutionTask | None:
        path = self.repository._task_path(task.project_id, task.plan_id, task.task_id)
        with self.repository._record_lock(path):
            current = self.repository._read_task(path)
            if current.status != "queued":
                return None
            claimed = replace(current, status="claimed", worker_id=self._worker_id,
                              lease_epoch=current.lease_epoch + 1,
                              task_version=current.task_version + 1, updated_at=_utcnow())
            self.repository._atomic_json(path, {"format_version": 1, "task": __import__("dataclasses").asdict(claimed)})
            return claimed

    def _worker(self) -> None:
        # No worker may inspect or claim durable work until the complete pool
        # has started. Startup rollback sets stop before opening this gate.
        self._worker_start_gate.wait()
        while not self._stop.is_set():
            task = None
            try:
                for project_dir in self.repository.root.iterdir() if self.repository.root.exists() else ():
                    if not project_dir.is_dir() or project_dir.is_symlink():
                        continue
                    for plan_dir in project_dir.iterdir():
                        if not plan_dir.is_dir() or plan_dir.is_symlink():
                            continue
                        for candidate in self.repository.list_tasks(project_dir.name, plan_dir.name):
                            if candidate.status == "queued":
                                task = self._claim(candidate)
                                if task:
                                    break
                        if task:
                            break
                    if task:
                        break
                if task:
                    self._execute(task)
                    continue
            except Exception:
                with self._lifecycle_lock:
                    self._fatal = True
                    self._stopping = True
                    self._stop.set()
                    if not self._reaper_started:
                        self._reaper_started = True
                        threading.Thread(
                            target=self._reap_workers, name="qe-task-worker-reaper", daemon=True
                        ).start()
                break
            self._wake.wait(0.5)
            self._wake.clear()

    def _execute(self, task: ExecutionTask) -> None:
        snapshot = self.repository.load_snapshot(
            task.project_id, task.plan_id, task.task_id, task.snapshot_digest
        )
        path = self.repository._task_path(task.project_id, task.plan_id, task.task_id)
        current = self.repository.load_task(task.project_id, task.plan_id, task.task_id)
        running = replace(current, status="running", task_version=current.task_version + 1,
                          updated_at=_utcnow())
        self.repository.update_task(running, expected_version=current.task_version)
        try:
            bundle = self.verification_runs.execute(
                run_id=snapshot["run_id"], project_id=snapshot["project_id"],
                revision=snapshot["head_revision"],
                case_ids=tuple(snapshot["selected_case_ids"]), policy=self.policy,
                plan_id=snapshot["plan_id"], diff_id=snapshot["diff_id"],
                attempt_number=snapshot["attempt_number"], triggered_by=snapshot["actor"],
                expected_case_fingerprints=snapshot["case_fingerprints"],
            )
            run_status = getattr(getattr(bundle, "run", None), "status", None)
            if run_status not in {"completed", "failed", "timed_out", "cancelled", "error"}:
                raise DurableExecutionServiceError("P5 execution returned without a terminal Run")
            final_status = "completed"  # Completion is orchestration state, not a passed test result.
            diagnostic = ()
        except Exception as exc:
            # A missing P5 Run is materially different from an unreadable Run
            # record. Only the repository's explicit not-found signal proves
            # that dispatch never committed a Run. Corruption, permission and
            # I/O failures leave execution state unknown and must quarantine.
            try:
                run = self.verification_records.load_run(snapshot["run_id"])
            except VerificationRecordNotFoundError:
                final_status = "failed"
                diagnostic = (f"execution orchestration error: {type(exc).__name__}",
                              "P5 Run was not found; no persisted Run is available")
            except Exception as lookup_exc:
                final_status = "needs_attention"
                diagnostic = (
                    f"execution orchestration error: {type(exc).__name__}",
                    f"P5 Run state could not be verified: {type(lookup_exc).__name__}",
                )
            else:
                if run is None:
                    final_status = "needs_attention"
                    diagnostic = (
                        f"execution orchestration error: {type(exc).__name__}",
                        "P5 Run lookup returned no record without an explicit not-found result",
                    )
                elif run.status in {"completed", "failed", "timed_out", "cancelled", "error"}:
                    final_status = "completed"
                    diagnostic = (f"execution orchestration error: {type(exc).__name__}",)
                else:
                    final_status = "needs_attention"
                    diagnostic = (f"execution orchestration error: {type(exc).__name__}",
                                  "P5 Run is not in a verified terminal state")
        latest = self.repository.load_task(task.project_id, task.plan_id, task.task_id)
        final = replace(latest, status=final_status,
                        quarantine_reason=("executor cleanup/recovery adapter not yet verified" if final_status == "needs_attention" else None),
                        diagnostics=latest.diagnostics + diagnostic,
                        task_version=latest.task_version + 1, updated_at=_utcnow())
        self.repository.update_task(final, expected_version=latest.task_version)

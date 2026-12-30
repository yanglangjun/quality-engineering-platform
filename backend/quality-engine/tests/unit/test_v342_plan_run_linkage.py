from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from api_discovery.verification import JsonVerificationRepository, VerificationRun
from api_discovery.verification.repository import VerificationRecordConflictError


def _run(**overrides):
    now = datetime.now(timezone.utc)
    values = dict(
        run_id="run-v342", project_id="project-1", revision="head-rev",
        case_ids=("case-1",), status="queued", created_at=now,
    )
    values.update(overrides)
    return VerificationRun(**values)


def test_plan_linkage_round_trips_and_is_immutable(tmp_path):
    repository = JsonVerificationRepository(tmp_path / "records")
    queued = _run(
        plan_id="plan-1", diff_id="diff-1", attempt_number=1,
        triggered_by="release-owner",
    )
    repository.save_run(queued)
    loaded = repository.load_run("run-v342")
    assert loaded == queued
    assert repository.list_plan_runs("project-1", "plan-1") == (queued,)

    started_at = queued.created_at + timedelta(seconds=1)
    running = replace(
        queued, status="running", started_at=started_at,
        execution_id="run-v342-execution", updated_at=started_at,
    )
    repository.save_run(running, expected_updated_at=queued.updated_at)
    assert repository.load_run("run-v342").plan_id == "plan-1"

    tampered = replace(
        running, status="failed", diff_id="diff-other",
        finished_at=started_at + timedelta(seconds=1),
        updated_at=started_at + timedelta(seconds=1),
    )
    with pytest.raises(VerificationRecordConflictError, match="plan linkage"):
        repository.save_run(tampered, expected_updated_at=running.updated_at)


def test_legacy_run_without_plan_fields_remains_readable(tmp_path):
    repository = JsonVerificationRepository(tmp_path / "records")
    legacy = _run()
    repository.save_run(legacy)
    loaded = repository.load_run("run-v342")
    assert loaded == legacy
    assert loaded.plan_id is None
    assert loaded.diff_id is None
    assert loaded.attempt_number is None
    assert loaded.triggered_by is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"attempt_number": 0},
        {"plan_id": "plan-1"},
        {"diff_id": "diff-1"},
        {"plan_id": "plan-1", "diff_id": "diff-1", "attempt_number": 1},
    ],
)
def test_plan_linkage_requires_complete_valid_metadata(overrides):
    with pytest.raises(ValueError):
        _run(**overrides)


def test_queued_run_can_only_be_closed_by_recovery_with_marker(tmp_path):
    repository = JsonVerificationRepository(tmp_path / "records")
    queued = _run()
    repository.save_run(queued)
    recovered = repository.recover_active_run(
        "run-v342", actor="system-recovery", reason="owner process lost",
        expected_updated_at=queued.updated_at, recovery_event_id="recovery-event-1",
        recovery_operation_id="recovery-operation-1", task_id="task-1",
    )
    assert recovered.status == "error"
    assert recovered.started_at is None
    assert recovered.finished_at is not None
    assert recovered.recovery_event_id == "recovery-event-1"
    assert recovered.recovery_operation_id == "recovery-operation-1"
    event = repository.load_recovery_event("recovery-event-1")
    assert event["status"] == "committed"
    assert event["task_id"] == "task-1"


def test_recovery_operation_is_idempotent_after_run_marker_commit(tmp_path):
    repository = JsonVerificationRepository(tmp_path / "records")
    queued = _run()
    repository.save_run(queued)
    first = repository.recover_active_run(
        "run-v342", actor="system-recovery", reason="owner process lost",
        expected_updated_at=queued.updated_at, recovery_event_id="recovery-event-2",
        recovery_operation_id="recovery-operation-2", task_id="task-2",
    )
    second = repository.recover_active_run(
        "run-v342", actor="system-recovery", reason="owner process lost",
        expected_updated_at=queued.updated_at, recovery_event_id="recovery-event-2",
        recovery_operation_id="recovery-operation-2", task_id="task-2",
    )
    assert second == first
    assert repository.load_recovery_event("recovery-event-2")["status"] == "committed"


def test_recovery_event_is_valid_json_and_has_real_newline(tmp_path):
    repository = JsonVerificationRepository(tmp_path / "records")
    queued = _run()
    repository.save_run(queued)
    repository.recover_active_run(
        "run-v342", actor="system-recovery", reason="owner process lost",
        expected_updated_at=queued.updated_at, recovery_event_id="recovery-event-3",
        recovery_operation_id="recovery-operation-3", task_id="task-3",
    )
    path = tmp_path / "records" / "recovery-events" / "recovery-event-3.json"
    raw = path.read_bytes()
    assert raw.endswith(b"\n")
    import json
    assert json.loads(raw)["status"] == "committed"


@pytest.mark.parametrize("event_id", ["../escape", "../../escape", r"..\\escape"])
def test_recovery_event_id_rejects_path_traversal_before_side_effects(tmp_path, event_id):
    repository = JsonVerificationRepository(tmp_path / "records")
    queued = _run()
    repository.save_run(queued)
    with pytest.raises(ValueError, match="safe identifier|invalid recovery event"):
        repository.recover_active_run(
            "run-v342", actor="system-recovery", reason="owner process lost",
            expected_updated_at=queued.updated_at, recovery_event_id=event_id,
            recovery_operation_id="recovery-operation-4", task_id="task-4",
        )
    assert not (tmp_path / "records" / "recovery-events").exists()
    assert not (tmp_path / "escape.json").exists()


def test_invalid_recovery_attempt_leaves_no_prepared_event(tmp_path):
    repository = JsonVerificationRepository(tmp_path / "records")
    queued = _run()
    repository.save_run(queued)
    running = replace(queued, status="running", started_at=queued.created_at + timedelta(seconds=1),
                      updated_at=queued.created_at + timedelta(seconds=1))
    repository.save_run(running, expected_updated_at=queued.updated_at)
    with pytest.raises(VerificationRecordConflictError, match="updated_at"):
        repository.recover_active_run(
            "run-v342", actor="system-recovery", reason="stale request",
            expected_updated_at=queued.updated_at, recovery_event_id="recovery-event-stale",
            recovery_operation_id="recovery-operation-stale", task_id="task-stale",
        )
    assert not (tmp_path / "records" / "recovery-events" / "recovery-event-stale.json").exists()


def test_save_run_cannot_forge_or_mutate_recovery_markers(tmp_path):
    repository = JsonVerificationRepository(tmp_path / "records")
    queued = _run()
    forged = replace(queued, recovery_event_id="forged-event",
                     recovery_operation_id="forged-operation")
    with pytest.raises(VerificationRecordConflictError, match="recover_active_run"):
        repository.save_run(forged)
    repository.save_run(queued)
    running_at = queued.created_at + timedelta(seconds=1)
    running = replace(queued, status="running", started_at=running_at, updated_at=running_at)
    repository.save_run(running, expected_updated_at=queued.updated_at)
    forged_terminal = replace(
        running, status="error", finished_at=running_at + timedelta(seconds=1),
        updated_at=running_at + timedelta(seconds=1), recovery_event_id="forged-event",
        recovery_operation_id="forged-operation",
    )
    with pytest.raises(VerificationRecordConflictError, match="recover_active_run"):
        repository.save_run(forged_terminal, expected_updated_at=running.updated_at)


def test_recovery_clock_rollback_does_not_leave_prepared_event(tmp_path):
    repository = JsonVerificationRepository(tmp_path / "records")
    queued = _run()
    future = queued.created_at + timedelta(days=2)
    running = replace(
        queued, status="running", started_at=future, updated_at=future,
    )
    repository.save_run(queued)
    repository.save_run(running, expected_updated_at=queued.updated_at)
    recovered = repository.recover_active_run(
        "run-v342", actor="system-recovery", reason="clock rollback",
        expected_updated_at=running.updated_at, recovery_event_id="recovery-clock",
        recovery_operation_id="recovery-clock-op", task_id="task-clock",
    )
    assert recovered.finished_at > future
    assert repository.load_recovery_event("recovery-clock")["status"] == "committed"


def test_recovery_event_internal_id_tampering_fails_closed(tmp_path):
    import json
    repository = JsonVerificationRepository(tmp_path / "records")
    queued = _run()
    repository.save_run(queued)
    repository.recover_active_run(
        "run-v342", actor="system-recovery", reason="marker integrity",
        expected_updated_at=queued.updated_at, recovery_event_id="recovery-integrity",
        recovery_operation_id="recovery-integrity-op", task_id="task-integrity",
    )
    path = tmp_path / "records" / "recovery-events" / "recovery-integrity.json"
    event = json.loads(path.read_text(encoding="utf-8"))
    event["event_id"] = "another-event"
    path.write_text(json.dumps(event), encoding="utf-8")
    with pytest.raises(ValueError, match="identity mismatch"):
        repository.recover_active_run(
            "run-v342", actor="system-recovery", reason="marker integrity",
            expected_updated_at=queued.updated_at, recovery_event_id="recovery-integrity",
            recovery_operation_id="recovery-integrity-op", task_id="task-integrity",
        )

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
    running = VerificationRun(
        **{
            **queued.__dict__ if hasattr(queued, "__dict__") else {
                field: getattr(queued, field)
                for field in queued.__dataclass_fields__
            },
            "status": "running", "started_at": started_at,
            "execution_id": "run-v342-execution", "updated_at": started_at,
        }
    )
    repository.save_run(running, expected_updated_at=queued.updated_at)
    assert repository.load_run("run-v342").plan_id == "plan-1"

    tampered = VerificationRun(
        **{
            **{
                field: getattr(running, field)
                for field in running.__dataclass_fields__
            },
            "diff_id": "diff-other",
            "updated_at": started_at + timedelta(seconds=1),
        }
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

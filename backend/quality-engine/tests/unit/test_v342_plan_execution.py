from dataclasses import replace
from datetime import datetime, timedelta, timezone
from threading import Event, Thread
from types import SimpleNamespace

import pytest

from api_discovery.test_assets.models import TestAssertion, TestCase, TestStep
from api_discovery.test_assets.repository import JsonTestAssetRepository
from api_discovery.test_assets.regression_plans import (
    RegressionPlanError, RegressionPlanNotFoundError, RegressionPlanService, RegressionPlanExecutionService,
)


class Projects:
    def get(self, project_id):
        return {"id": project_id}


class Regression:
    def build(self, project_id, diff_id):
        return {
            "base_snapshot_id": "a" * 64, "head_snapshot_id": "b" * 64,
            "base_revision": "base-rev", "head_revision": "head-rev",
            "changed_assets": {"api_refs": ["api-1"], "schema_refs": []},
            "impacted_assets": {"api_refs": [], "schema_refs": []},
            "impacted_asset_keys": [], "coverage_gaps": [],
            "candidates": [{"case_id": "case-1", "status": "approved"}],
        }


def _case():
    now = datetime.now(timezone.utc)
    return TestCase(
        case_id="case-1", project_id="p1", scenario_id="scenario-1",
        name="Smoke", objective="Verify API",
        steps=(TestStep(step_id="step-1", kind="custom", name="Check response", order=1),),
        assertions=(TestAssertion(assertion_id="assert-1", actual="response.status", operator="exists"),),
        status="approved", created_at=now, updated_at=now,
    )


class Records:
    def __init__(self):
        self.runs = []

    def list_plan_runs(self, project_id, plan_id):
        return tuple(run for run in self.runs
                     if run.project_id == project_id and run.plan_id == plan_id)


class RunService:
    def __init__(self, records, entered=None, release=None):
        self.records = records
        self.entered = entered
        self.release = release
        self.calls = []

    def execute(self, **kwargs):
        self.calls.append(kwargs)
        run = SimpleNamespace(
            run_id=kwargs["run_id"], project_id=kwargs["project_id"],
            plan_id=kwargs["plan_id"], diff_id=kwargs["diff_id"],
            attempt_number=kwargs["attempt_number"], triggered_by=kwargs["triggered_by"],
            status="running",
        )
        self.records.runs.append(run)
        if self.entered is not None:
            self.entered.set()
        if self.release is not None:
            assert self.release.wait(5), "test did not release the first execution"
        run.status = "completed"
        return run


def _services(tmp_path, run_service=None, records=None):
    assets_root = tmp_path / "assets"
    assets = JsonTestAssetRepository(assets_root / "p1")
    assets.save_case(_case())
    plans = RegressionPlanService(
        Projects(), Regression(), assets_root, tmp_path / "plans"
    )
    plan = plans.create("p1", "d" * 64, ["case-1"])
    records = records or Records()
    run_service = run_service or RunService(records)
    executor = RegressionPlanExecutionService(plans, run_service, records, policy="fixed-policy")
    return plans, assets, plan, records, run_service, executor


def test_explicit_start_uses_plan_revision_and_allocates_independent_attempts(tmp_path):
    _, _, plan, records, runs, service = _services(tmp_path)

    first = service.start("p1", plan["plan_id"], "release-owner")
    second = service.start("p1", plan["plan_id"], "release-owner")

    assert first.run_id != second.run_id
    assert [call["attempt_number"] for call in runs.calls] == [1, 2]
    assert all(call["revision"] == "head-rev" for call in runs.calls)
    assert all(call["case_ids"] == ("case-1",) for call in runs.calls)
    assert all(call["policy"] == "fixed-policy" for call in runs.calls)
    assert all(call["triggered_by"] == "release-owner" for call in runs.calls)
    assert all(call["expected_case_fingerprints"] == plan["case_fingerprints"] for call in runs.calls)
    assert len(records.list_plan_runs("p1", plan["plan_id"])) == 2


def test_start_rejects_stale_plan_before_invoking_run_service(tmp_path):
    plans, assets, plan, _, runs, service = _services(tmp_path)
    original = assets.load_case("case-1")
    assets.save_case(replace(original, name="Changed", updated_at=original.updated_at + timedelta(seconds=1)),
                     expected_updated_at=original.updated_at)

    with pytest.raises(RegressionPlanError, match="ready"):
        service.start("p1", plan["plan_id"], "release-owner")
    assert runs.calls == []
    assert plans.get("p1", plan["plan_id"])["status"] == "stale"


def test_start_rejects_existing_active_attempt(tmp_path):
    _, _, plan, records, runs, service = _services(tmp_path)
    records.runs.append(SimpleNamespace(
        project_id="p1", plan_id=plan["plan_id"], attempt_number=1, status="running"
    ))

    with pytest.raises(RegressionPlanError, match="active execution"):
        service.start("p1", plan["plan_id"], "release-owner")
    assert runs.calls == []


def test_concurrent_starts_are_serialized_and_receive_distinct_attempts(tmp_path):
    entered, release = Event(), Event()
    records = Records()
    runs = RunService(records, entered=entered, release=release)
    _, _, plan, _, _, service = _services(tmp_path, runs, records)
    results, errors = [], []
    second_started = Event()

    def start(mark_started=False):
        if mark_started:
            second_started.set()
        try:
            results.append(service.start("p1", plan["plan_id"], "release-owner"))
        except Exception as exc:
            errors.append(exc)

    first = Thread(target=start)
    second = Thread(target=start, args=(True,))
    first.start()
    assert entered.wait(5), "first execution did not enter"
    second.start()
    assert second_started.wait(5), "second start thread did not begin"
    assert len(runs.calls) == 1  # second start is blocked on the per-plan lock
    release.set()
    first.join(5)
    second.join(5)

    assert not first.is_alive() and not second.is_alive()
    assert errors == []
    assert sorted(call["attempt_number"] for call in runs.calls) == [1, 2]
    assert len({call["run_id"] for call in runs.calls}) == 2
    assert len(results) == 2

def test_nonexistent_plan_does_not_create_project_directory_or_lock_file(tmp_path):
    _, _, _, _, runs, service = _services(tmp_path)
    plan_root = service.plans.repository.root
    missing_project_dir = plan_root / "missing-project"

    with pytest.raises(RegressionPlanNotFoundError):
        service.start("missing-project", "plan-does-not-exist", "release-owner")

    assert not missing_project_dir.exists()
    assert runs.calls == []


def test_empty_actor_is_rejected_before_lock_or_execution(tmp_path):
    _, _, plan, _, runs, service = _services(tmp_path)

    with pytest.raises(RegressionPlanError, match="actor"):
        service.start("p1", plan["plan_id"], "   ")

    assert runs.calls == []


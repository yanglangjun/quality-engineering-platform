from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from api_discovery.test_assets.models import TestAssertion, TestCase, TestStep
from api_discovery.test_assets.repository import JsonTestAssetRepository
from api_discovery.test_assets.regression_plans import (
    JsonRegressionPlanRepository, RegressionPlanError, RegressionPlanNotFoundError, RegressionPlanService,
)


class Projects:
    def get(self, project_id):
        return {"id": project_id}


class Regression:
    def build(self, project_id, diff_id):
        assert project_id == "p1"
        assert diff_id == "d" * 64
        return {
            "base_snapshot_id": "a" * 64, "head_snapshot_id": "b" * 64,
            "base_revision": "base-rev", "head_revision": "head-rev",
            "changed_assets": {"api_refs": ["api-1"], "schema_refs": []},
            "impacted_assets": {"api_refs": [], "schema_refs": []},
            "impacted_asset_keys": [], "coverage_gaps": [],
            "candidates": [{"case_id": "case-1", "status": "approved"}],
        }


def _case(status="approved", updated_at=None):
    now = updated_at or datetime.now(timezone.utc)
    return TestCase(
        case_id="case-1", project_id="p1", scenario_id="scenario-1",
        name="Smoke", objective="Verify API",
        steps=(TestStep(step_id="step-1", kind="custom", name="Check response", order=1),),
        assertions=(TestAssertion(assertion_id="assert-1", actual="response.status", operator="exists"),),
        status=status,
        created_at=now, updated_at=now,
    )


def _service(tmp_path):
    assets_root = tmp_path / "assets"
    JsonTestAssetRepository(assets_root / "p1").save_case(_case())
    return RegressionPlanService(
        Projects(), Regression(), assets_root, tmp_path / "plans"
    ), assets_root


def test_create_persists_approved_selection_and_never_dispatches(tmp_path):
    service, _ = _service(tmp_path)
    plan = service.create("p1", "d" * 64, ["case-1"])
    assert plan["status"] == "ready"
    assert plan["selected_case_ids"] == ["case-1"]
    assert plan["base_revision"] == "base-rev"
    assert plan["case_fingerprints"]["case-1"]["sha256"]
    assert service.get("p1", plan["plan_id"])["status"] == "ready"


@pytest.mark.parametrize("selected", [[], ["case-1", "case-1"], ["unknown"]])
def test_rejects_empty_duplicate_or_non_candidate_selection(tmp_path, selected):
    service, _ = _service(tmp_path)
    with pytest.raises(RegressionPlanError):
        service.create("p1", "d" * 64, selected)


def test_rejects_non_approved_case(tmp_path):
    assets_root = tmp_path / "assets"
    JsonTestAssetRepository(assets_root / "p1").save_case(_case("draft"))
    service = RegressionPlanService(Projects(), Regression(), assets_root, tmp_path / "plans")
    with pytest.raises(RegressionPlanError, match="approved"):
        service.create("p1", "d" * 64, ["case-1"])


def test_case_change_marks_plan_stale_and_repeated_request_is_idempotent(tmp_path):
    service, assets_root = _service(tmp_path)
    first = service.create("p1", "d" * 64, ["case-1"])
    second = service.create("p1", "d" * 64, ["case-1"])
    assert first["plan_id"] == second["plan_id"]
    repository = JsonTestAssetRepository(assets_root / "p1")
    original = repository.load_case("case-1")
    changed = replace(original, name="Changed", updated_at=original.updated_at + timedelta(seconds=1))
    repository.save_case(changed, expected_updated_at=original.updated_at)
    detail = service.get("p1", first["plan_id"])
    assert detail["status"] == "stale"
    assert detail["stale_reasons"]


def test_plan_repository_is_project_scoped(tmp_path):
    service, _ = _service(tmp_path)
    plan = service.create("p1", "d" * 64, ["case-1"])
    repository = JsonRegressionPlanRepository(tmp_path / "plans")
    with pytest.raises(Exception):
        repository.load("p2", plan["plan_id"])



def test_invalid_plan_id_is_reported_as_not_found(tmp_path):
    repository = JsonRegressionPlanRepository(tmp_path / "plans")
    with pytest.raises(RegressionPlanNotFoundError):
        repository.load("p1", "../escape")

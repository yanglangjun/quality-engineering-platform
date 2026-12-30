from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from threading import Barrier

import pytest

from api_discovery.test_assets import (JsonTestAssetRepository, TestAssertion, TestAssetConflictError,
    TestAssetCoverageAnalyzer, TestCase, TestScenario, TestStep)


NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)


def _scenario(**overrides):
    values = dict(scenario_id="scenario-user-read", project_id="ruoyi", name="Read user",
        objective="Verify user read contract", api_refs=("api:ruoyi:GET:/system/user/{id}",),
        schema_refs=("schema:ruoyi:ruoyi.User",), risk_refs=("risk:user-read-auth",), revision_refs=("a" * 40,),
        status="approved", created_at=NOW, updated_at=NOW)
    values.update(overrides)
    return TestScenario(**values)


def _case(**overrides):
    values = dict(case_id="case-user-found", project_id="ruoyi", scenario_id="scenario-user-read",
        name="Read existing user", objective="Existing user returns expected contract",
        steps=(TestStep("step-1", "http_request", "GET user",
            {"method": "GET", "path": "/system/user/{id}"}, 0),),
        assertions=(TestAssertion("assert-1", "$.code", "equals", 200),),
        api_refs=("api:ruoyi:GET:/system/user/{id}",), schema_refs=("schema:ruoyi:ruoyi.User",),
        risk_refs=("risk:user-read-auth",), status="approved", created_at=NOW, updated_at=NOW)
    values.update(overrides)
    return TestCase(**values)


def test_test_case_normalizes_steps_and_rejects_duplicate_ids():
    case = _case(steps=(TestStep("second", "custom", "second", order=2),
                        TestStep("first", "custom", "first", order=1)))
    assert [step.step_id for step in case.steps] == ["first", "second"]
    with pytest.raises(ValueError, match="unique"):
        _case(steps=(TestStep("same", "custom", "one"), TestStep("same", "custom", "two", order=1)))


def test_approved_case_requires_assertion():
    with pytest.raises(ValueError, match="assertion"):
        _case(assertions=())


def test_repository_round_trip_and_project_listing(tmp_path):
    repository = JsonTestAssetRepository(tmp_path / "test-assets")
    scenario, case = _scenario(), _case()
    repository.save_scenario(scenario)
    repository.save_case(case)
    assert repository.load_scenario(scenario.scenario_id) == scenario
    assert repository.load_case(case.case_id) == case
    assert repository.list_scenarios("ruoyi") == (scenario,)
    assert repository.list_cases("ruoyi", scenario_id=scenario.scenario_id) == (case,)
    assert repository.list_cases("another-project") == ()


def test_repository_requires_optimistic_lock_for_updates(tmp_path):
    repository = JsonTestAssetRepository(tmp_path)
    original = _scenario()
    repository.save_scenario(original)
    changed = replace(original, description="reviewed",
        updated_at=datetime(2026, 12, 29, tzinfo=timezone.utc))
    with pytest.raises(TestAssetConflictError):
        repository.save_scenario(changed)
    repository.save_scenario(changed, expected_updated_at=original.updated_at)
    assert repository.load_scenario(original.scenario_id) == changed


def test_repository_rejects_unsupported_format_version(tmp_path):
    repository = JsonTestAssetRepository(tmp_path)
    path = repository.scenarios / "bad.json"
    path.parent.mkdir(parents=True)
    path.write_text('{"format_version": 999, "asset": {}}', encoding="utf-8")
    with pytest.raises(ValueError, match="format version"):
        repository.load_scenario("bad")


def test_coverage_only_counts_approved_assets_in_approved_scenarios():
    approved = _scenario()
    pending_scenario = _scenario(scenario_id="pending", status="in_review",
        api_refs=("api:ruoyi:POST:/system/user",), risk_refs=("risk:write",))
    pending_case = _case(case_id="pending-case", scenario_id="pending",
        api_refs=("api:ruoyi:POST:/system/user",), risk_refs=("risk:write",))
    report = TestAssetCoverageAnalyzer().analyze(project_id="ruoyi",
        required_api_refs=("api:ruoyi:GET:/system/user/{id}", "api:ruoyi:POST:/system/user"),
        required_schema_refs=("schema:ruoyi:ruoyi.User", "schema:ruoyi:ruoyi.Role"),
        required_risk_refs=("risk:user-read-auth", "risk:write"),
        scenarios=(approved, pending_scenario), cases=(_case(), pending_case))
    assert report.covered_api_refs == ("api:ruoyi:GET:/system/user/{id}",)
    assert report.uncovered_api_refs == ("api:ruoyi:POST:/system/user",)
    assert report.covered_schema_refs == ("schema:ruoyi:ruoyi.User",)
    assert report.uncovered_schema_refs == ("schema:ruoyi:ruoyi.Role",)
    assert report.uncovered_risk_refs == ("risk:write",)
    assert [gap.target_type for gap in report.gaps] == ["api", "schema", "risk"]


def test_coverage_does_not_mix_projects():
    report = TestAssetCoverageAnalyzer().analyze(project_id="other",
        required_api_refs=("api:ruoyi:GET:/system/user/{id}",), scenarios=(_scenario(),), cases=(_case(),))
    assert report.uncovered_api_refs == ("api:ruoyi:GET:/system/user/{id}",)



@pytest.mark.parametrize("unsafe_id", ["../escape", "../../escape", "/tmp/escape", "nested/id", r"nested\\id", ".", ".."])
def test_asset_ids_reject_path_components(unsafe_id):
    with pytest.raises(ValueError, match="scenario_id"):
        _scenario(scenario_id=unsafe_id)
    with pytest.raises(ValueError, match="case_id"):
        _case(case_id=unsafe_id)


def test_repository_rejects_traversal_for_load_and_save(tmp_path):
    repository = JsonTestAssetRepository(tmp_path / "assets")
    outside = tmp_path / "escape.json"
    with pytest.raises(ValueError, match="asset_id"):
        repository.load_scenario("../escape")
    with pytest.raises(ValueError, match="asset_id"):
        repository.load_case(str(outside))
    with pytest.raises(ValueError, match="scenario_id"):
        repository.save_scenario(_scenario(scenario_id="../escape"))
    with pytest.raises(ValueError, match="case_id"):
        repository.save_case(_case(case_id="../escape"))
    assert not outside.exists()


def test_repository_rejects_updates_without_advancing_updated_at(tmp_path):
    repository = JsonTestAssetRepository(tmp_path)
    original = _scenario()
    repository.save_scenario(original)
    advanced = replace(original, description="first update",
        updated_at=datetime(2026, 12, 29, tzinfo=timezone.utc))
    repository.save_scenario(advanced, expected_updated_at=original.updated_at)
    unchanged_version = replace(advanced, description="stale second update")
    with pytest.raises(TestAssetConflictError, match="strictly later"):
        repository.save_scenario(unchanged_version, expected_updated_at=advanced.updated_at)
    assert repository.load_scenario(original.scenario_id) == advanced



def test_repository_serializes_concurrent_optimistic_updates(tmp_path):
    repository = JsonTestAssetRepository(tmp_path / "assets")
    original = _scenario()
    repository.save_scenario(original)
    contenders = 16
    barrier = Barrier(contenders)
    next_version = datetime(2026, 12, 29, tzinfo=timezone.utc)

    def update(index):
        candidate = replace(original, description=f"writer-{index}", updated_at=next_version)
        barrier.wait(timeout=5)
        try:
            repository.save_scenario(candidate, expected_updated_at=original.updated_at)
            return ("saved", index)
        except TestAssetConflictError:
            return ("conflict", index)

    with ThreadPoolExecutor(max_workers=contenders) as pool:
        outcomes = list(pool.map(update, range(contenders)))

    saved = [index for status, index in outcomes if status == "saved"]
    conflicts = [index for status, index in outcomes if status == "conflict"]
    assert len(saved) == 1
    assert len(conflicts) == contenders - 1
    persisted = repository.load_scenario(original.scenario_id)
    assert persisted.description == f"writer-{saved[0]}"
    assert persisted.updated_at == next_version

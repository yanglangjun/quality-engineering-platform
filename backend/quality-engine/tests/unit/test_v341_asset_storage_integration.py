import pytest
from datetime import datetime, timezone
from types import SimpleNamespace

from api_discovery.ai_analysis.service import JsonAnalysisRepository
from api_discovery.test_assets import (
    JsonTestAssetRepository, RegressionPlanService, RegressionSelectionService, TestAssetService,
)


class Projects:
    def get(self, project_id):
        return {"id": project_id}


def _analysis():
    return {
        "analysis_id": "analysis-plan-e2e", "project_id": "project-1",
        "diff_id": "d" * 64, "context_fingerprint": "f" * 64,
        "base_revision": "a" * 40, "head_revision": "b" * 40,
        "proposals": [{
            "proposal_id": "proposal-e2e", "status": "approved", "kind": "case",
            "title": "Verify user API", "objective": "Check response contract",
            "rationale": "End-to-end storage contract.",
            "priority": "high", "api_refs": ["api-user"], "schema_refs": [],
            "risk_refs": [], "evidence_refs": ["ev-1"], "preconditions": [],
            "steps": [{"order": 1, "kind": "http_request", "name": "GET user",
                       "description": "Call endpoint."}],
            "assertions": [{"actual": "status", "operator": "equals",
                            "expected": 200, "message": "OK"}],
        }],
    }


def _regression_service(tmp_path, monkeypatch, test_root):
    import api_discovery.test_assets.regression as regression_module

    class QualityRepo:
        def __init__(self, root):
            pass

        def load_diff(self, diff_id):
            return SimpleNamespace(
                project_id="project-1", base_snapshot_id="a" * 64,
                head_snapshot_id="b" * 64,
                changes=(SimpleNamespace(asset_key="api:project-1:GET:/users"),),
                impacts=(SimpleNamespace(asset_key="api:project-1:GET:/users"),),
            )

        def load_snapshot(self, snapshot_id):
            api = SimpleNamespace(
                api_id="api-user",
                endpoint=SimpleNamespace(http_methods=("GET",), path="/users"),
            )
            return SimpleNamespace(
                project_id="project-1", apis=(api,), schemas=(),
                revision=SimpleNamespace(revision="base" if snapshot_id.startswith("a") else "head"),
            )

    class EmptyAnalysisRepo:
        def __init__(self, root):
            pass

        def list(self, project_id):
            return []

    monkeypatch.setattr(regression_module, "JsonQualityAssetRepository", QualityRepo)
    monkeypatch.setattr(regression_module, "JsonAnalysisRepository", EmptyAnalysisRepo)
    return RegressionSelectionService(Projects(), tmp_path / "quality", test_root, tmp_path / "analyses")


def test_converted_and_approved_product_case_enters_regression_plan(tmp_path, monkeypatch):
    test_root = tmp_path / "test-assets"
    analysis_root = tmp_path / "analyses"
    JsonAnalysisRepository(analysis_root).save("project-1", _analysis(), create=True)

    product_assets = TestAssetService(Projects(), test_root, analysis_root)
    converted = product_assets.convert_proposal("project-1", "analysis-plan-e2e", "proposal-e2e")
    case = converted["case"]
    reviewed = product_assets.update_status(
        "project-1", "cases", case["case_id"], "in_review", case["updated_at"]
    )
    approved = product_assets.update_status(
        "project-1", "cases", case["case_id"], "approved", reviewed["updated_at"]
    )

    canonical_case = test_root / "project-1" / "cases" / (case["case_id"] + ".json")
    assert canonical_case.is_file()
    assert not (test_root / "cases" / (case["case_id"] + ".json")).exists()

    regression = _regression_service(tmp_path, monkeypatch, test_root)
    selection = regression.build("project-1", "d" * 64)
    assert case["case_id"] in {item["case_id"] for item in selection["candidates"]}
    assert next(item for item in selection["candidates"] if item["case_id"] == case["case_id"])["status"] == "approved"

    plans = RegressionPlanService(Projects(), regression, test_root, tmp_path / "plans")
    plan = plans.create("project-1", "d" * 64, [case["case_id"]])
    assert plan["status"] == "ready"
    assert plan["selected_case_ids"] == [case["case_id"]]
    assert plan["case_fingerprints"][case["case_id"]]["updated_at"] == approved["updated_at"]


def test_legacy_flat_asset_is_migrated_and_lifecycle_updates_canonical_file(tmp_path):
    test_root = tmp_path / "test-assets"
    legacy = JsonTestAssetRepository(test_root)
    now = datetime.now(timezone.utc)
    from api_discovery.test_assets.models import TestAssertion, TestCase, TestStep

    case = TestCase(
        case_id="legacy-p1", project_id="project-1", scenario_id="legacy-scenario",
        name="Legacy", objective="Preserve old asset",
        steps=(TestStep(step_id="step-1", kind="custom", name="Check", order=1),),
        assertions=(TestAssertion(assertion_id="assert-1", actual="status",
                                  operator="exists"),),
        created_at=now, updated_at=now,
    )
    legacy.save_case(case)

    service = TestAssetService(Projects(), test_root, tmp_path / "analyses")
    assert [item["case_id"] for item in service.list("project-1")["cases"]] == ["legacy-p1"]
    canonical = test_root / "project-1" / "cases" / "legacy-p1.json"
    assert canonical.is_file()
    reviewed = service.update_status(
        "project-1", "cases", "legacy-p1", "in_review", now.isoformat()
    )
    # Repeated reads and a second lifecycle transition must not compare the
    # evolved canonical record against the immutable legacy source as a conflict.
    assert service.get("project-1", "cases", "legacy-p1")["status"] == "in_review"
    assert service.list("project-1")["cases"][0]["status"] == "in_review"
    approved = service.update_status(
        "project-1", "cases", "legacy-p1", "approved", reviewed["updated_at"]
    )
    assert approved["status"] == "approved"
    assert service.get("project-1", "cases", "legacy-p1")["status"] == "approved"
    assert service.list("project-1")["cases"][0]["status"] == "approved"
    assert JsonTestAssetRepository(test_root / "project-1").load_case("legacy-p1").status == "approved"
    # The original V3.2 record remains untouched as a recovery source.
    assert legacy.load_case("legacy-p1").status == "draft"



def test_existing_pre_marker_lifecycle_migration_is_recognized(tmp_path):
    from dataclasses import replace
    from datetime import timedelta
    from api_discovery.test_assets.repository import migrate_legacy_project_assets
    from api_discovery.test_assets.models import TestAssertion, TestCase, TestStep

    test_root = tmp_path / "test-assets"
    legacy = JsonTestAssetRepository(test_root)
    now = datetime.now(timezone.utc)
    source = TestCase(
        case_id="pre-marker-case", project_id="project-1", scenario_id="scenario-1",
        name="Legacy", objective="Previously migrated before markers existed",
        steps=(TestStep(step_id="step-1", kind="custom", name="Check", order=1),),
        assertions=(TestAssertion(assertion_id="assert-1", actual="status", operator="exists"),),
        created_at=now, updated_at=now,
    )
    legacy.save_case(source)
    canonical = JsonTestAssetRepository(test_root / "project-1")
    canonical.save_case(replace(source, status="in_review", updated_at=now + timedelta(seconds=1)))
    # Simulate a canonical copy created by the previous release: no marker.
    migrate_legacy_project_assets(test_root, "project-1")
    service = TestAssetService(Projects(), test_root, tmp_path / "analyses")
    assert service.get("project-1", "cases", "pre-marker-case")["status"] == "in_review"
    assert service.list("project-1")["cases"][0]["status"] == "in_review"


def test_conflicting_preexisting_canonical_asset_is_not_overwritten(tmp_path):
    from dataclasses import replace
    from api_discovery.test_assets.repository import TestAssetConflictError, migrate_legacy_project_assets

    test_root = tmp_path / "test-assets"
    legacy = JsonTestAssetRepository(test_root)
    now = datetime.now(timezone.utc)
    from api_discovery.test_assets.models import TestAssertion, TestCase, TestStep

    source = TestCase(
        case_id="conflict-case", project_id="project-1", scenario_id="scenario-1",
        name="Legacy source", objective="Original content",
        steps=(TestStep(step_id="step-1", kind="custom", name="Check", order=1),),
        assertions=(TestAssertion(assertion_id="assert-1", actual="status", operator="exists"),),
        created_at=now, updated_at=now,
    )
    legacy.save_case(source)
    canonical = JsonTestAssetRepository(test_root / "project-1")
    conflicting = replace(source, name="Different independently-created asset")
    canonical.save_case(conflicting)
    with pytest.raises(TestAssetConflictError, match="Conflicting legacy"):
        migrate_legacy_project_assets(test_root, "project-1")
    assert canonical.load_case("conflict-case").name == "Different independently-created asset"



def test_non_ascii_corrupt_migration_marker_is_rebuilt(tmp_path):
    from api_discovery.test_assets.models import TestAssertion, TestCase, TestStep

    test_root = tmp_path / "test-assets"
    legacy = JsonTestAssetRepository(test_root)
    now = datetime.now(timezone.utc)
    case = TestCase(
        case_id="damaged-marker", project_id="project-1", scenario_id="scenario-1",
        name="Legacy", objective="Recover damaged marker",
        steps=(TestStep(step_id="step-1", kind="custom", name="Check", order=1),),
        assertions=(TestAssertion(assertion_id="assert-1", actual="status", operator="exists"),),
        created_at=now, updated_at=now,
    )
    legacy.save_case(case)
    service = TestAssetService(Projects(), test_root, tmp_path / "analyses")
    service.list("project-1")
    marker = test_root / "project-1" / ".legacy-migrations" / "cases" / "damaged-marker.sha256"
    marker.write_bytes(b"\\xff\\xfe\\x00")

    assert service.get("project-1", "cases", "damaged-marker")["status"] == "draft"
    expected = __import__("hashlib").sha256(
        (test_root / "cases" / "damaged-marker.json").read_bytes()
    ).hexdigest()
    assert marker.read_text(encoding="ascii") == expected + "\\n"


def test_legacy_migration_marker_directory_symlink_is_rejected(tmp_path):
    from api_discovery.test_assets.models import TestAssertion, TestCase, TestStep
    from api_discovery.test_assets.repository import TestAssetConflictError, migrate_legacy_project_assets

    test_root = tmp_path / "test-assets"
    legacy = JsonTestAssetRepository(test_root)
    now = datetime.now(timezone.utc)
    case = TestCase(
        case_id="symlink-marker", project_id="project-1", scenario_id="scenario-1",
        name="Legacy", objective="Do not write outside project storage",
        steps=(TestStep(step_id="step-1", kind="custom", name="Check", order=1),),
        assertions=(TestAssertion(assertion_id="assert-1", actual="status", operator="exists"),),
        created_at=now, updated_at=now,
    )
    legacy.save_case(case)
    target_root = test_root / "project-1"
    target_root.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (target_root / ".legacy-migrations").symlink_to(outside, target_is_directory=True)

    with pytest.raises(TestAssetConflictError, match="must not be a symlink"):
        migrate_legacy_project_assets(test_root, "project-1")
    assert not list(outside.rglob("*.sha256"))
    assert (test_root / "cases" / "symlink-marker.json").is_file()


def test_legacy_migration_marker_file_symlink_is_rejected(tmp_path):
    from api_discovery.test_assets.models import TestAssertion, TestCase, TestStep
    from api_discovery.test_assets.repository import TestAssetConflictError, migrate_legacy_project_assets

    test_root = tmp_path / "test-assets"
    legacy = JsonTestAssetRepository(test_root)
    now = datetime.now(timezone.utc)
    case = TestCase(
        case_id="symlink-marker-file", project_id="project-1", scenario_id="scenario-1",
        name="Legacy", objective="Do not follow marker symlinks",
        steps=(TestStep(step_id="step-1", kind="custom", name="Check", order=1),),
        assertions=(TestAssertion(assertion_id="assert-1", actual="status", operator="exists"),),
        created_at=now, updated_at=now,
    )
    legacy.save_case(case)
    marker_dir = test_root / "project-1" / ".legacy-migrations" / "cases"
    marker_dir.mkdir(parents=True)
    outside = tmp_path / "outside-marker"
    outside.write_text("do-not-overwrite", encoding="ascii")
    (marker_dir / "symlink-marker-file.sha256").symlink_to(outside)

    with pytest.raises(TestAssetConflictError, match="must not be a symlink"):
        migrate_legacy_project_assets(test_root, "project-1")
    assert outside.read_text(encoding="ascii") == "do-not-overwrite"

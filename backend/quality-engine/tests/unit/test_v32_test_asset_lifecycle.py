from datetime import datetime, timezone

import pytest

from api_discovery.ai_analysis.service import JsonAnalysisRepository
from api_discovery.test_assets import TestAssetService, TestAssetServiceError


class Projects:
    def get(self, project_id):
        return {"id": project_id}


def _analysis(status="approved"):
    return {
        "analysis_id": "analysis-1", "project_id": "project-1",
        "diff_id": "d" * 64, "context_fingerprint": "f" * 64,
        "base_revision": "a" * 40, "head_revision": "b" * 40,
        "proposals": [{
            "proposal_id": "proposal-1", "status": status, "kind": "case",
            "title": "Verify user API", "objective": "Check response contract",
            "rationale": "The API response changed.", "priority": "high",
            "api_refs": ["api-user"], "schema_refs": ["SysUser"],
            "risk_refs": ["risk-auth"], "evidence_refs": ["ev-1"],
            "preconditions": ["Use test account."],
            "steps": [{"order": 1, "kind": "http_request", "name": "GET user", "description": "Call endpoint."}],
            "assertions": [{"actual": "status", "operator": "equals", "expected": 200, "message": "OK"}],
        }],
    }


def _service(tmp_path, status="approved"):
    analysis_root = tmp_path / "analyses"
    JsonAnalysisRepository(analysis_root).save("project-1", _analysis(status), create=True)
    return TestAssetService(Projects(), tmp_path / "assets", analysis_root)


def test_only_approved_proposals_can_be_promoted(tmp_path):
    service = _service(tmp_path, "pending_review")
    with pytest.raises(TestAssetServiceError, match="Only approved"):
        service.convert_proposal("project-1", "analysis-1", "proposal-1")


def test_conversion_creates_draft_assets_with_full_provenance(tmp_path):
    service = _service(tmp_path)
    result = service.convert_proposal("project-1", "analysis-1", "proposal-1")
    assert result["status"] == "draft"
    assert result["execution_status"] == "not_executed"
    assert result["scenario"]["source_diff_id"] == "d" * 64
    assert result["case"]["source_context_fingerprint"] == "f" * 64
    assert result["case"]["evidence_refs"] == ["ev-1"]
    assert result["case"]["revision_refs"] == ["a" * 40, "b" * 40]
    assert result["case"]["steps"][0]["config"]["description"] == "Call endpoint."
    assert result["case"]["assertions"][0]["operator"] == "equals"


def test_conversion_is_idempotent_and_returns_same_ids(tmp_path):
    service = _service(tmp_path)
    first = service.convert_proposal("project-1", "analysis-1", "proposal-1")
    second = service.convert_proposal("project-1", "analysis-1", "proposal-1")
    assert first["scenario"]["scenario_id"] == second["scenario"]["scenario_id"]
    assert first["case"]["case_id"] == second["case"]["case_id"]
    assert service.list("project-1")["total"] == 2


def test_lifecycle_requires_valid_transition_and_optimistic_timestamp(tmp_path):
    service = _service(tmp_path)
    result = service.convert_proposal("project-1", "analysis-1", "proposal-1")
    case = result["case"]
    with pytest.raises(TestAssetServiceError, match="Invalid lifecycle"):
        service.update_status("project-1", "cases", case["case_id"], "approved", case["updated_at"])
    reviewed = service.update_status("project-1", "cases", case["case_id"], "in_review", case["updated_at"])
    approved = service.update_status("project-1", "cases", case["case_id"], "approved", reviewed["updated_at"])
    assert approved["status"] == "approved"
    with pytest.raises(Exception):
        service.update_status("project-1", "cases", case["case_id"], "retired", case["updated_at"])


def test_assets_are_project_scoped(tmp_path):
    service = _service(tmp_path)
    result = service.convert_proposal("project-1", "analysis-1", "proposal-1")
    with pytest.raises(Exception):
        service.get("another-project", "cases", result["case"]["case_id"])

from pathlib import Path
from types import SimpleNamespace

import pytest

from api_discovery.ai_analysis.service import (
    AnalysisError,
    JsonAnalysisRepository,
    OpenAICompatibleProvider,
    RiskAnalysisService,
)


def _context():
    return {
        "assets": {
            "api-ref-1": {"type": "api", "path": "/system/user"},
            "SysUser": {"type": "schema", "name": "SysUser"},
        },
        "evidence": {"ev-1": {"location": "SysUser.java", "line_start": 10}},
        "changes": [{"change_id": "change-1"}],
    }


def _output():
    return {
        "overall_risk": "high",
        "summary": "A changed user API contract needs focused regression coverage.",
        "risks": [{
            "level": "high",
            "title": "User response contract changed",
            "rationale": "A persisted schema field changed.",
            "affected_asset_refs": ["api-ref-1", "SysUser"],
            "evidence_refs": ["ev-1"],
            "change_refs": ["change-1"],
            "uncertainty": "Consumer usage outside this repository is unknown.",
            "recommended_verification": "Verify response compatibility and field serialization.",
        }],
        "proposals": [{
            "kind": "case",
            "title": "Verify user response contract",
            "objective": "Confirm the user API response remains compatible.",
            "rationale": "The changed schema is referenced by the API.",
            "priority": "high",
            "api_refs": ["api-ref-1"],
            "schema_refs": ["SysUser"],
            "risk_refs": ["User response contract changed"],
            "evidence_refs": ["ev-1"],
            "preconditions": ["Use an authorized test account."],
            "steps": [{"kind": "http_request", "name": "Request user list", "description": "Call GET /system/user/list."}],
            "assertions": [{"actual": "response.status", "operator": "equals", "expected": 200, "message": "Request succeeds."}],
        }],
    }


def test_v31_validates_and_normalizes_grounded_ai_output():
    risks, proposals = RiskAnalysisService._validate_output(_output(), _context())

    assert risks[0]["change_refs"] == ["change-1"]
    assert proposals[0]["status"] == "pending_review"
    assert proposals[0]["steps"][0]["order"] == 1
    assert proposals[0]["api_refs"] == ["api-ref-1"]


def test_v31_rejects_invented_asset_and_evidence_references():
    output = _output()
    output["risks"][0]["affected_asset_refs"] = ["made-up-api"]

    with pytest.raises(AnalysisError, match="outside the selected diff context"):
        RiskAnalysisService._validate_output(output, _context())


def test_v31_rejects_unknown_assertion_operator():
    output = _output()
    output["proposals"][0]["assertions"][0]["operator"] = "execute-shell"

    with pytest.raises(AnalysisError, match="invalid assertion"):
        RiskAnalysisService._validate_output(output, _context())


def test_v31_analysis_repository_persists_and_scopes_records(tmp_path: Path):
    repository = JsonAnalysisRepository(tmp_path)
    record = {"analysis_id": "analysis-1", "project_id": "project-1", "status": "completed"}
    repository.save("project-1", record, create=True)

    assert repository.load("project-1", "analysis-1") == record
    assert repository.list("project-1") == [record]
    with pytest.raises(AnalysisError, match="already exists"):
        repository.save("project-1", record, create=True)
    with pytest.raises(Exception):
        repository.load("other-project", "analysis-1")


def test_v31_provider_reports_missing_configuration_without_network_access():
    provider = OpenAICompatibleProvider(environ={})

    assert provider.available is False
    with pytest.raises(AnalysisError, match="not configured"):
        provider.generate({})


def test_v31_proposal_review_is_explicit_and_one_way():
    class Projects:
        def get(self, project_id):
            return {"id": project_id}

    class Repository:
        def __init__(self):
            self.record = {
                "analysis_id": "analysis-1",
                "project_id": "project-1",
                "proposals": [{
                    "proposal_id": "proposal-1",
                    "status": "pending_review",
                    "review_history": [],
                }],
            }

        def load(self, project_id, analysis_id):
            assert project_id == "project-1"
            assert analysis_id == "analysis-1"
            return self.record

        def save(self, project_id, record):
            self.record = record

    service = RiskAnalysisService.__new__(RiskAnalysisService)
    service.projects = Projects()
    service.repository = Repository()

    approved = service.review("project-1", "analysis-1", "proposal-1", "approved", "Looks good")
    proposal = approved["proposals"][0]
    assert proposal["status"] == "approved"
    assert proposal["review_history"][0]["reviewer"] == "local-user"
    assert proposal["review_history"][0]["note"] == "Looks good"

    with pytest.raises(AnalysisError, match="Only pending"):
        service.review("project-1", "analysis-1", "proposal-1", "rejected")



def test_v31_context_uses_stable_refs_for_persisted_evidence(tmp_path: Path, monkeypatch):
    from api_discovery.ai_analysis import service as analysis_service
    from api_discovery.diff.models import AssetChange, QualityDiff
    from api_discovery.models.evidence import Evidence

    project_id = "project-1"
    diff_id = "d" * 64
    base_id = "a" * 64
    head_id = "b" * 64
    evidence = Evidence(
        source_type="java",
        location="SysUserController.java",
        extraction_method="annotation",
        line_start=12,
        line_end=14,
        symbol="list",
        excerpt="@GetMapping(\"/list\")",
    )
    change = AssetChange(
        change_id="change-1",
        asset_type="api",
        asset_key=f"api:{project_id}:GET:/system/user/list",
        change_type="modified",
        before_evidence=(evidence,),
        after_evidence=(evidence,),
    )
    diff = QualityDiff(
        diff_id=diff_id,
        project_id=project_id,
        base_snapshot_id=base_id,
        head_snapshot_id=head_id,
        changes=(change,),
        impacts=(),
    )

    class Projects:
        def get(self, requested_project_id):
            assert requested_project_id == project_id

    class Assets:
        def __init__(self, root):
            pass

        def load_diff(self, requested_diff_id):
            assert requested_diff_id == diff_id
            return diff

        def load_snapshot(self, snapshot_id):
            assert snapshot_id in {base_id, head_id}
            return SimpleNamespace(
                project_id=project_id,
                revision=SimpleNamespace(revision="1" * 40 if snapshot_id == base_id else "2" * 40),
                apis=(),
                schemas=(),
            )

    monkeypatch.setattr(analysis_service, "JsonQualityAssetRepository", Assets)
    service = RiskAnalysisService(Projects(), tmp_path, tmp_path / "analyses", provider=object())

    context = service._context(project_id, diff_id)

    evidence_refs = context["changes"][0]["before_evidence_refs"]
    assert len(evidence_refs) == 1
    assert evidence_refs[0].startswith("ev-")
    assert evidence_refs[0] in context["evidence"]
    assert context["changes"][0]["after_evidence_refs"] == evidence_refs


def test_v31_invalid_proposal_output_has_consistent_failure_code(tmp_path: Path):
    class Projects:
        def get(self, project_id):
            return {"id": project_id}

    class Provider:
        provider_id = "stub"
        model = "stub-model"

        def generate(self, context):
            output = _output()
            output["proposals"][0]["assertions"][0]["operator"] = "execute-shell"
            return output

    service = RiskAnalysisService(Projects(), tmp_path, tmp_path / "analyses", provider=Provider())
    service._context = lambda project_id, diff_id: {
        **_context(),
        "project_id": project_id,
        "diff_id": diff_id,
        "base_snapshot_id": "a" * 64,
        "head_snapshot_id": "b" * 64,
        "base_revision": "1" * 40,
        "head_revision": "2" * 40,
    }

    record = service.create("project-1", "d" * 64)

    assert record["status"] == "failed"
    assert record["failure_code"] == "invalid_provider_output"
    assert record["proposals"] == []

"""Approved AI proposal conversion and project-scoped test asset management."""
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
from typing import Any

from api_discovery.ai_analysis import AnalysisNotFoundError, JsonAnalysisRepository
from .models import TestAssertion, TestCase, TestScenario, TestStep
from .repository import (JsonTestAssetRepository, TestAssetConflictError, TestAssetNotFoundError, migrate_legacy_project_assets)


class TestAssetServiceError(ValueError):
    """Invalid test asset operation."""

    __test__ = False


def _json_value(value):
    """Convert dataclass values into JSON-native containers recursively."""
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def _json_asset(value):
    data = _json_value(asdict(value))
    for key in ("created_at", "updated_at"):
        data[key] = data[key].isoformat()
    return data


def _stable_id(prefix: str, *parts: str) -> str:
    digest = hashlib.sha256(":".join(parts).encode("utf-8")).hexdigest()[:24]
    return prefix + "-" + digest


class TestAssetService:
    """Promote approved AI proposals into draft assets; never execute tests."""

    __test__ = False

    def __init__(self, projects, storage_root: Path | str, analysis_root: Path | str):
        self.projects = projects
        self.storage_root = Path(storage_root)
        self.analyses = JsonAnalysisRepository(analysis_root)

    def _repository(self, project_id: str) -> JsonTestAssetRepository:
        migrate_legacy_project_assets(self.storage_root, project_id)
        return JsonTestAssetRepository(self.storage_root / project_id)

    def list(self, project_id: str) -> dict[str, Any]:
        self.projects.get(project_id)
        repository = self._repository(project_id)
        scenarios = repository.list_scenarios(project_id)
        cases = repository.list_cases(project_id)
        return {"scenarios": [_json_asset(item) for item in scenarios],
                "cases": [_json_asset(item) for item in cases],
                "total": len(scenarios) + len(cases)}

    def get(self, project_id: str, kind: str, asset_id: str) -> dict[str, Any]:
        self.projects.get(project_id)
        if kind not in {"scenarios", "cases"}:
            raise TestAssetNotFoundError("Test asset was not found")
        repository = self._repository(project_id)
        try:
            item = repository.load_scenario(asset_id) if kind == "scenarios" else repository.load_case(asset_id)
        except TestAssetNotFoundError as exc:
            raise TestAssetNotFoundError("Test asset was not found") from exc
        if item.project_id != project_id:
            raise TestAssetNotFoundError("Test asset was not found")
        return _json_asset(item)

    def convert_proposal(self, project_id: str, analysis_id: str, proposal_id: str) -> dict[str, Any]:
        self.projects.get(project_id)
        analysis = self.analyses.load(project_id, analysis_id)
        proposal = next((item for item in analysis.get("proposals", [])
                         if item.get("proposal_id") == proposal_id), None)
        if proposal is None:
            raise AnalysisNotFoundError("Test design proposal was not found")
        if proposal.get("status") != "approved":
            raise TestAssetServiceError("Only approved proposals can be converted to test assets")
        scenario_id = _stable_id("scenario", project_id, analysis_id, proposal_id)
        case_id = _stable_id("case", project_id, analysis_id, proposal_id)
        now = datetime.now(timezone.utc)
        source = {
            "source_analysis_id": analysis_id, "source_proposal_id": proposal_id,
            "source_diff_id": analysis["diff_id"],
            "source_context_fingerprint": analysis["context_fingerprint"],
            "evidence_refs": tuple(proposal.get("evidence_refs", ())),
            "revision_refs": tuple(value for value in (analysis.get("base_revision"), analysis.get("head_revision")) if value),
        }
        scenario = TestScenario(
            scenario_id=scenario_id, project_id=project_id, name=proposal["title"],
            objective=proposal["objective"], api_refs=tuple(proposal.get("api_refs", ())),
            schema_refs=tuple(proposal.get("schema_refs", ())), risk_refs=tuple(proposal.get("risk_refs", ())),
            status="draft", description=proposal.get("rationale"), created_at=now, updated_at=now, **source
        )
        # Deterministic IDs make retries safe and allow a retry to repair a partial conversion.
        try:
            repository = self._repository(project_id)
            persisted_scenario = repository.load_scenario(scenario_id)
            if (persisted_scenario.source_analysis_id, persisted_scenario.source_proposal_id) != (analysis_id, proposal_id):
                raise TestAssetConflictError("deterministic scenario ID belongs to another source")
        except TestAssetNotFoundError:
            try:
                repository.save_scenario(scenario)
                persisted_scenario = scenario
            except TestAssetConflictError:
                persisted_scenario = repository.load_scenario(scenario_id)
                if (persisted_scenario.source_analysis_id, persisted_scenario.source_proposal_id) != (analysis_id, proposal_id):
                    raise
        steps = tuple(TestStep(
            step_id="step-" + str(index + 1), kind=item["kind"], name=item["name"],
            config={"description": item["description"]}, order=item["order"]
        ) for index, item in enumerate(proposal.get("steps", ())))
        assertions = tuple(TestAssertion(
            assertion_id="assert-" + str(index + 1), actual=item["actual"],
            operator=item["operator"], expected=item.get("expected"), message=item.get("message") or None
        ) for index, item in enumerate(proposal.get("assertions", ())))
        case = TestCase(
            case_id=case_id, project_id=project_id, scenario_id=scenario_id,
            name=proposal["title"], objective=proposal["objective"], steps=steps,
            assertions=assertions, api_refs=tuple(proposal.get("api_refs", ())),
            schema_refs=tuple(proposal.get("schema_refs", ())), risk_refs=tuple(proposal.get("risk_refs", ())),
            status="draft", priority=proposal.get("priority", "normal"),
            preconditions=tuple(proposal.get("preconditions", ())), description=proposal.get("rationale"),
            created_at=now, updated_at=now, **source
        )
        try:
            repository = self._repository(project_id)
            persisted_case = repository.load_case(case_id)
            if (persisted_case.source_analysis_id, persisted_case.source_proposal_id) != (analysis_id, proposal_id):
                raise TestAssetConflictError("deterministic case ID belongs to another source")
        except TestAssetNotFoundError:
            try:
                repository.save_case(case)
                persisted_case = case
            except TestAssetConflictError:
                persisted_case = repository.load_case(case_id)
                if (persisted_case.source_analysis_id, persisted_case.source_proposal_id) != (analysis_id, proposal_id):
                    raise
        return {"scenario": _json_asset(persisted_scenario), "case": _json_asset(persisted_case),
                "status": "draft", "execution_status": "not_executed"}

    def update_status(self, project_id: str, kind: str, asset_id: str,
                      status: str, expected_updated_at: str) -> dict[str, Any]:
        self.projects.get(project_id)
        if kind not in {"scenarios", "cases"}:
            raise TestAssetServiceError("Asset kind must be scenarios or cases")
        if status not in {"draft", "in_review", "approved", "retired"}:
            raise TestAssetServiceError("Unsupported test asset lifecycle status")
        if not expected_updated_at:
            raise TestAssetServiceError("expected_updated_at is required")
        try:
            expected = datetime.fromisoformat(expected_updated_at)
        except ValueError as exc:
            raise TestAssetNotFoundError("Test asset was not found or timestamp is invalid") from exc
        # Migration conflicts are integrity errors (HTTP 409), not missing assets.
        # Keep migration outside the lookup exception handler so ValueError subclasses
        # such as TestAssetConflictError retain their original meaning.
        repository = self._repository(project_id)
        try:
            item = repository.load_scenario(asset_id) if kind == "scenarios" else repository.load_case(asset_id)
        except (ValueError, TestAssetNotFoundError) as exc:
            raise TestAssetNotFoundError("Test asset was not found") from exc
        if item.project_id != project_id:
            raise TestAssetNotFoundError("Test asset was not found")
        allowed = {"draft": {"in_review"}, "in_review": {"draft", "approved"}, "approved": {"retired"}, "retired": set()}
        if status != item.status and status not in allowed[item.status]:
            raise TestAssetServiceError(f"Invalid lifecycle transition: {item.status} -> {status}")
        updated_at = datetime.now(timezone.utc)
        if updated_at <= item.updated_at:
            updated_at = item.updated_at + timedelta(microseconds=1)
        updated = replace(item, status=status, updated_at=updated_at)
        if kind == "scenarios":
            repository.save_scenario(updated, expected_updated_at=expected)
        else:
            repository.save_case(updated, expected_updated_at=expected)
        return _json_asset(updated)

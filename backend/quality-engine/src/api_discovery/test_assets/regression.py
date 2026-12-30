"""Deterministic change-impact mapping and human-reviewed regression selection."""
from __future__ import annotations

from api_discovery.ai_analysis.service import JsonAnalysisRepository
from api_discovery.versioning.fingerprint import normalize_api_path
from api_discovery.versioning.json_repository import JsonQualityAssetRepository
from .repository import JsonTestAssetRepository, migrate_legacy_project_assets


class RegressionSelectionError(ValueError):
    """Invalid or unavailable regression selection request."""


class RegressionSelectionService:
    """Build a traceable regression candidate set; never dispatch test execution."""

    def __init__(self, projects, quality_root, test_root, analysis_root):
        self.projects = projects
        self.quality_root = quality_root
        self.test_root = test_root
        self.analyses = JsonAnalysisRepository(analysis_root)

    def build(self, project_id: str, diff_id: str, selected_case_ids=None):
        self.projects.get(project_id)
        if not isinstance(diff_id, str) or len(diff_id) != 64 or any(c not in "0123456789abcdef" for c in diff_id):
            raise RegressionSelectionError("Invalid diff identifier")
        if selected_case_ids is None:
            selected_case_ids = []
        if not isinstance(selected_case_ids, list) or any(not isinstance(value, str) for value in selected_case_ids):
            raise RegressionSelectionError("selected_case_ids must be an array of strings")
        quality = JsonQualityAssetRepository(self.quality_root / project_id)
        try:
            diff = quality.load_diff(diff_id)
            base = quality.load_snapshot(diff.base_snapshot_id)
            head = quality.load_snapshot(diff.head_snapshot_id)
        except (FileNotFoundError, KeyError, ValueError) as exc:
            raise RegressionSelectionError("The selected diff or its snapshots are unavailable") from exc
        if diff.project_id != project_id or base.project_id != project_id or head.project_id != project_id:
            raise RegressionSelectionError("Diff and snapshots must belong to the selected project")

        changed_keys = {item.asset_key for item in diff.changes}
        impacted_keys = {item.asset_key for item in diff.impacts}
        changed_api_keys = {key for key in changed_keys if key.startswith("api:")}
        impacted_api_keys = {key for key in impacted_keys if key.startswith("api:")}

        def schema_names(keys):
            names = set()
            for key in keys:
                if key.startswith("schema:"):
                    names.add(key.split(":", 2)[-1])
                elif key.startswith(("field:", "effective-field:")):
                    parts = key.split(":")
                    if len(parts) >= 4:
                        names.add(parts[2])
                elif key.startswith("effective:"):
                    names.add(key.split(":", 2)[-1])
            return names

        direct_schema_refs = schema_names(changed_keys)
        impacted_schema_refs = schema_names(impacted_keys) - direct_schema_refs

        def resolve_api_refs(keys):
            refs = set()
            for snapshot in (base, head):
                for api in snapshot.apis:
                    methods = ",".join(sorted(api.endpoint.http_methods))
                    key = f"api:{project_id}:{methods}:{normalize_api_path(api.endpoint.path)}"
                    if key in keys:
                        refs.add(api.api_id)
            return refs

        direct_api_refs = resolve_api_refs(changed_api_keys)
        impacted_api_refs = resolve_api_refs(impacted_api_keys) - direct_api_refs
        direct_refs = direct_api_refs | direct_schema_refs
        all_api_refs = direct_api_refs | impacted_api_refs
        all_schema_refs = direct_schema_refs | impacted_schema_refs
        all_refs = all_api_refs | all_schema_refs

        risks = []
        for record in self.analyses.list(project_id):
            if record.get("diff_id") == diff_id and record.get("status") == "completed":
                risks = record.get("risks", [])
                break
        risk_by_ref = {}
        for risk in risks:
            for ref in risk.get("affected_asset_refs", []):
                risk_by_ref.setdefault(ref, []).append(risk)

        migrate_legacy_project_assets(self.test_root, project_id)
        assets = JsonTestAssetRepository(self.test_root / project_id)
        scenarios = assets.list_scenarios(project_id)
        cases = assets.list_cases(project_id)
        scenario_by_id = {item.scenario_id: item for item in scenarios}
        candidates, covered_approved = [], set()
        for case in cases:
            scenario = scenario_by_id.get(case.scenario_id)
            matched_api = sorted(set(case.api_refs) & all_api_refs)
            matched_schema = sorted(set(case.schema_refs) & all_schema_refs)
            direct_case_api = sorted(set(case.api_refs) & direct_api_refs)
            direct_case_schema = sorted(set(case.schema_refs) & direct_schema_refs)
            impacted_case_api = sorted(set(case.api_refs) & impacted_api_refs)
            impacted_case_schema = sorted(set(case.schema_refs) & impacted_schema_refs)
            affected_risk_ids = {
                value
                for ref in matched_api + matched_schema
                for risk in risk_by_ref.get(ref, [])
                for value in (risk.get("risk_id"), risk.get("title")) if value
            }
            matched_risks = sorted(set(case.risk_refs) & affected_risk_ids)
            if not (matched_api or matched_schema or matched_risks):
                continue
            reasons = []
            if direct_case_api:
                reasons.append("关联直接变更 API")
            if direct_case_schema:
                reasons.append("关联直接变更 Schema/字段")
            if impacted_case_api or impacted_case_schema:
                reasons.append("关联间接影响资产")
            if matched_risks:
                reasons.append("关联当前 Diff 风险")
            if case.status == "approved":
                covered_approved.update(direct_case_api + direct_case_schema)
            candidates.append({
                "case_id": case.case_id, "scenario_id": case.scenario_id,
                "scenario_name": scenario.name if scenario else None,
                "name": case.name, "status": case.status, "priority": case.priority,
                "matched_api_refs": matched_api, "matched_schema_refs": matched_schema,
                "direct_api_refs": direct_case_api, "direct_schema_refs": direct_case_schema,
                "impacted_api_refs": impacted_case_api, "impacted_schema_refs": impacted_case_schema,
                "matched_risk_refs": matched_risks, "reasons": reasons,
                "recommended": case.status == "approved",
                "selected": case.case_id in selected_case_ids,
            })
        candidates.sort(key=lambda item: (
            {"critical": 0, "high": 1, "normal": 2, "low": 3}.get(item["priority"], 4),
            {"approved": 0, "in_review": 1, "draft": 2, "retired": 3}.get(item["status"], 4),
            item["case_id"],
        ))
        candidate_ids = {item["case_id"] for item in candidates}
        if any(not isinstance(value, str) for value in selected_case_ids) or not set(selected_case_ids) <= candidate_ids:
            raise RegressionSelectionError("Selected case IDs must belong to the returned candidate set")

        gaps = [{
            "target_type": "api" if ref in direct_api_refs else "schema",
            "target_ref": ref,
            "reason": "没有已批准的测试用例覆盖该变更资产",
        } for ref in sorted(direct_refs - covered_approved)]
        return {
            "project_id": project_id, "diff_id": diff_id,
            "base_snapshot_id": diff.base_snapshot_id, "head_snapshot_id": diff.head_snapshot_id,
            "base_revision": base.revision.revision, "head_revision": head.revision.revision,
            "changed_assets": {"api_refs": sorted(direct_api_refs), "schema_refs": sorted(direct_schema_refs)},
            "impacted_assets": {"api_refs": sorted(impacted_api_refs), "schema_refs": sorted(impacted_schema_refs)},
            "impacted_asset_keys": sorted(impacted_keys),
            "candidates": candidates, "coverage_gaps": gaps,
            "selection": {"status": "human_review_required",
                          "selected_case_ids": sorted(set(selected_case_ids))},
            "execution": {"status": "not_started", "message": "回归范围建议尚未执行任何测试"},
        }

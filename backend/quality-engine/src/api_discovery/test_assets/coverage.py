"""Deterministic test-asset coverage analysis."""
from dataclasses import dataclass

from .models import TestCase, TestScenario


@dataclass(frozen=True, slots=True)
class CoverageGap:
    target_type: str
    target_ref: str
    reason: str


@dataclass(frozen=True, slots=True)
class CoverageReport:
    project_id: str
    covered_api_refs: tuple[str, ...]
    uncovered_api_refs: tuple[str, ...]
    covered_schema_refs: tuple[str, ...]
    uncovered_schema_refs: tuple[str, ...]
    covered_risk_refs: tuple[str, ...]
    uncovered_risk_refs: tuple[str, ...]
    gaps: tuple[CoverageGap, ...]


class TestAssetCoverageAnalyzer:
    """Compare required quality/risk targets with approved reusable test assets."""
    def analyze(self, *, project_id: str, required_api_refs: tuple[str, ...] = (),
                required_schema_refs: tuple[str, ...] = (), required_risk_refs: tuple[str, ...] = (),
                scenarios: tuple[TestScenario, ...] = (), cases: tuple[TestCase, ...] = ()) -> CoverageReport:
        approved_scenarios = {item.scenario_id: item for item in scenarios
                              if item.project_id == project_id and item.status == "approved"}
        approved_cases = tuple(item for item in cases if item.project_id == project_id
                               and item.status == "approved" and item.scenario_id in approved_scenarios)
        api_refs, schema_refs, risk_refs = set(), set(), set()
        for scenario in approved_scenarios.values():
            api_refs.update(scenario.api_refs)
            schema_refs.update(scenario.schema_refs)
            risk_refs.update(scenario.risk_refs)
        for case in approved_cases:
            api_refs.update(case.api_refs)
            schema_refs.update(case.schema_refs)
            risk_refs.update(case.risk_refs)

        def normalized(values):
            return tuple(sorted(set(values)))

        required_apis, required_schemas, required_risks = (
            set(normalized(required_api_refs)), set(normalized(required_schema_refs)),
            set(normalized(required_risk_refs)))
        uncovered_apis, uncovered_schemas, uncovered_risks = (
            required_apis - api_refs, required_schemas - schema_refs, required_risks - risk_refs)
        gaps = tuple(
            [CoverageGap("api", ref, "no approved test scenario or case covers this API") for ref in sorted(uncovered_apis)]
            + [CoverageGap("schema", ref, "no approved test scenario or case covers this schema") for ref in sorted(uncovered_schemas)]
            + [CoverageGap("risk", ref, "no approved test scenario or case covers this risk") for ref in sorted(uncovered_risks)]
        )
        return CoverageReport(project_id, normalized(api_refs & required_apis), normalized(uncovered_apis),
            normalized(schema_refs & required_schemas), normalized(uncovered_schemas),
            normalized(risk_refs & required_risks), normalized(uncovered_risks), gaps)

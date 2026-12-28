from datetime import datetime, timedelta, timezone
import hashlib

import pytest

from api_discovery.verification import (
    ArtifactRecord, JsonVerificationRepository, QualityGatePolicy,
    QualityGateService, TestCaseResult, TestReport, VerificationRun,
)


NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)


def _persist_run(tmp_path, outcomes, *, status="completed", include_report=True):
    repo = JsonVerificationRepository(tmp_path)
    case_ids = tuple(f"case-{i}" for i in range(len(outcomes)))
    run = VerificationRun(
        run_id="run-gate", project_id="project-a", revision="rev-123",
        case_ids=case_ids, status="running",
        created_at=NOW, started_at=NOW + timedelta(seconds=1),
    )
    repo.save_run(run)
    terminal = VerificationRun(
        run_id=run.run_id, project_id=run.project_id, revision=run.revision,
        case_ids=run.case_ids, status=status, created_at=run.created_at,
        started_at=run.started_at, finished_at=NOW + timedelta(seconds=2),
        execution_id=None, report_id="report-gate",
        updated_at=NOW + timedelta(seconds=3),
    )
    repo.save_run(terminal, expected_updated_at=run.updated_at)
    for index, outcome in enumerate(outcomes):
        repo.save_case_result(TestCaseResult(
            result_id=f"result-{index}", run_id=run.run_id,
            case_id=case_ids[index], outcome=outcome,
        ))
    if include_report:
        artifact = ArtifactRecord(
            artifact_id="artifact-gate", run_id=run.run_id, kind="junit",
            relative_path="runs/run-gate/junit.xml", media_type="application/xml",
            size_bytes=1, sha256=hashlib.sha256(b"x").hexdigest(),
        )
        repo.save_artifact(artifact)
        counts = {}
        for outcome in outcomes:
            counts[outcome] = counts.get(outcome, 0) + 1
        repo.save_report(TestReport(
            report_id="report-gate", run_id=run.run_id,
            source_artifact_id=artifact.artifact_id, parser_version="1",
            counts=counts,
        ))
    return repo


def test_gate_passes_only_when_all_persisted_cases_meet_policy(tmp_path):
    repo = _persist_run(tmp_path, ["passed", "passed"])
    service = QualityGateService(repo)
    result = service.evaluate("run-gate")
    assert result.decision == "passed"
    assert result.project_id == "project-a"
    assert result.revision == "rev-123"
    assert result.counts == {"passed": 2}
    assert result.pass_rate == 1.0
    assert result.reasons == ("all_policy_conditions_met",)
    assert repo.load_gate_evaluation(result.evaluation_id) == result
    assert service.evaluate("run-gate") == result
    assert result.minimum_pass_rate == 1.0
    assert result.max_failed_cases == 0


def test_gate_fails_for_assertion_failure_and_pass_rate(tmp_path):
    repo = _persist_run(tmp_path, ["passed", "failed"])
    result = QualityGateService(repo).evaluate(
        "run-gate", QualityGatePolicy(minimum_pass_rate=0.9)
    )
    assert result.decision == "failed"
    assert set(result.reasons) == {"failed_cases_exceed_limit", "pass_rate_below_minimum"}


def test_gate_is_inconclusive_for_missing_report(tmp_path):
    repo = _persist_run(tmp_path, ["passed"], include_report=False)
    result = QualityGateService(repo).evaluate("run-gate")
    assert result.decision == "inconclusive"
    assert "validated_report_missing_or_inconsistent" in result.reasons


def test_gate_is_inconclusive_for_error_run_even_if_partial_case_passed(tmp_path):
    repo = _persist_run(tmp_path, ["passed"], status="error")
    result = QualityGateService(repo).evaluate("run-gate")
    assert result.decision == "inconclusive"
    assert "run_did_not_complete_normally" in result.reasons


def test_gate_policy_can_allow_bounded_skips(tmp_path):
    repo = _persist_run(tmp_path, ["passed", "skipped"])
    strict = QualityGateService(repo).evaluate("run-gate")
    assert strict.decision == "failed"
    permissive = QualityGateService(repo).evaluate(
        "run-gate", QualityGatePolicy(
            policy_id="allow-one-skip", max_skipped_cases=1,
            minimum_pass_rate=0.5,
        )
    )
    assert permissive.decision == "passed"


@pytest.mark.parametrize("kwargs", [
    {"minimum_pass_rate": -0.1},
    {"minimum_pass_rate": 1.1},
    {"max_failed_cases": -1},
    {"max_error_cases": True},
    {"policy_id": "../unsafe"},
])
def test_gate_policy_rejects_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        QualityGatePolicy(**kwargs)


def test_gate_repository_rejects_revision_mismatch(tmp_path):
    repo = _persist_run(tmp_path, ["passed"])
    result = QualityGateService(repo).evaluate("run-gate")
    from dataclasses import replace
    with pytest.raises(ValueError, match="project/revision"):
        repo.save_gate_evaluation(replace(result, revision="other-revision"))

def test_gate_is_inconclusive_when_selected_case_result_is_missing(tmp_path):
    repo = _persist_run(tmp_path, ["passed", "passed"])
    (repo.case_results / "result-1.json").unlink()
    result = QualityGateService(repo).evaluate("run-gate")
    assert result.decision == "inconclusive"
    assert "case_results_incomplete" in result.reasons


def test_gate_is_inconclusive_for_unknown_case_outcome(tmp_path):
    repo = _persist_run(tmp_path, ["unknown"])
    result = QualityGateService(repo).evaluate("run-gate")
    assert result.decision == "inconclusive"
    assert "unknown_case_outcomes_present" in result.reasons


def test_gate_is_inconclusive_when_report_counts_do_not_match_results(tmp_path):
    import json
    repo = _persist_run(tmp_path, ["passed"])
    report_path = repo.reports / "report-gate.json"
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    payload["record"]["counts"] = {"failed": 1}
    report_path.write_text(json.dumps(payload), encoding="utf-8")
    result = QualityGateService(repo).evaluate("run-gate")
    assert result.decision == "inconclusive"
    assert "validated_report_missing_or_inconsistent" in result.reasons

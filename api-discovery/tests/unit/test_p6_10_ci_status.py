from datetime import datetime, timedelta, timezone
import hashlib
import json

import pytest

from api_discovery.verification import (
    ArtifactRecord, JsonVerificationRepository, QualityGatePolicy,
    QualityGateService, QualityGateStatusService, TestCaseResult, TestReport,
    VerificationRun,
)


BASE = datetime(2026, 12, 28, tzinfo=timezone.utc)


def create_run(repo, run_id, revision, outcomes, offset):
    case_ids = tuple(f"case-{index}" for index in range(len(outcomes)))
    created = BASE + timedelta(minutes=offset)
    running = VerificationRun(
        run_id=run_id, project_id="ci-project", revision=revision,
        case_ids=case_ids, status="running", created_at=created,
        started_at=created + timedelta(seconds=1),
    )
    repo.save_run(running)
    terminal = VerificationRun(
        run_id=run_id, project_id="ci-project", revision=revision,
        case_ids=case_ids, status="failed" if "failed" in outcomes else "completed",
        created_at=created, started_at=running.started_at,
        finished_at=created + timedelta(seconds=2), report_id=f"report-{run_id}",
        updated_at=created + timedelta(seconds=3),
    )
    repo.save_run(terminal, expected_updated_at=running.updated_at)
    counts = {}
    for index, outcome in enumerate(outcomes):
        repo.save_case_result(TestCaseResult(
            result_id=f"result-{run_id}-{index}", run_id=run_id,
            case_id=case_ids[index], outcome=outcome,
        ))
        counts[outcome] = counts.get(outcome, 0) + 1
    artifact = ArtifactRecord(
        artifact_id=f"artifact-{run_id}", run_id=run_id, kind="junit",
        relative_path=f"runs/{run_id}/junit.xml", media_type="application/xml",
        size_bytes=1, sha256=hashlib.sha256(b"junit").hexdigest(),
    )
    repo.save_artifact(artifact)
    repo.save_report(TestReport(
        report_id=f"report-{run_id}", run_id=run_id,
        source_artifact_id=artifact.artifact_id, parser_version="1", counts=counts,
    ))
    return QualityGateService(repo).evaluate(run_id)


@pytest.mark.parametrize(
    ("outcomes", "decision", "conclusion", "exit_code"),
    [
        (["passed", "passed"], "passed", "success", 0),
        (["passed", "failed"], "failed", "failure", 1),
        (["unknown"], "inconclusive", "neutral", 2),
    ],
)
def test_ci_status_maps_persisted_gate_decisions(tmp_path, outcomes, decision, conclusion, exit_code):
    repo = JsonVerificationRepository(tmp_path)
    evaluation = create_run(repo, "ci-run", "rev-ci", outcomes, 1)
    status = QualityGateStatusService(repo).status("ci-run")

    assert status.evaluation_id == evaluation.evaluation_id
    assert status.decision == decision
    assert status.conclusion == conclusion
    assert status.exit_code == exit_code
    payload = status.as_payload()
    assert payload["schema_version"] == "1"
    assert payload["status"] == "completed"
    assert payload["conclusion"] == conclusion
    assert payload["title"] == f"Quality gate {decision}"
    assert payload["exit_code"] == exit_code
    assert payload["provenance"]["revision"] == "rev-ci"
    assert json.loads(json.dumps(payload)) == payload


def test_ci_status_is_policy_scoped_and_requires_persisted_evaluation(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    create_run(repo, "ci-run", "rev-ci", ["passed", "failed"], 1)
    strict = QualityGatePolicy(policy_id="strict", version="1", max_failed_cases=0)
    QualityGateService(repo).evaluate("ci-run", strict)
    status = QualityGateStatusService(repo).status("ci-run", policy=strict)
    assert status.policy == strict
    assert status.decision == "failed"

    unmatched = QualityGatePolicy(policy_id="strict", version="2", max_failed_cases=0)
    with pytest.raises(ValueError, match="no persisted"):
        QualityGateStatusService(repo).status("ci-run", policy=unmatched)


def test_ci_status_is_read_only_and_deterministic(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    create_run(repo, "ci-run", "rev-ci", ["passed"], 1)
    before = {
        str(path.relative_to(tmp_path)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in tmp_path.rglob("*.json")
    }
    service = QualityGateStatusService(repo)
    first = service.status("ci-run")
    second = service.status("ci-run")
    after = {
        str(path.relative_to(tmp_path)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in tmp_path.rglob("*.json")
    }
    assert first == second
    assert first.as_payload() == second.as_payload()
    assert before == after


def test_ci_status_validates_inputs_and_requires_existing_evidence(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    service = QualityGateStatusService(repo)
    with pytest.raises(ValueError, match="run_id"):
        service.status(" ")
    with pytest.raises(TypeError, match="QualityGatePolicy"):
        service.status("ci-run", policy=object())
    with pytest.raises(FileNotFoundError):
        service.status("missing-run")

    create_run(repo, "ci-run", "rev-ci", ["passed"], 1)
    with pytest.raises(ValueError, match="no persisted"):
        service.status("ci-run", policy=QualityGatePolicy(policy_id="other"))

from datetime import datetime, timedelta, timezone
import hashlib
import io
import json

import pytest

from api_discovery.cli.quality_gate import main
from api_discovery.verification import (
    ArtifactRecord, JsonVerificationRepository, QualityGatePolicy,
    QualityGateService, TestCaseResult, TestReport, VerificationRun,
)


BASE = datetime(2026, 12, 28, tzinfo=timezone.utc)


def create_evaluation(repo, run_id, outcomes, policy=None):
    case_ids = tuple(f"case-{index}" for index in range(len(outcomes)))
    created = BASE + timedelta(minutes=1)
    running = VerificationRun(
        run_id=run_id, project_id="cli-project", revision="rev-cli",
        case_ids=case_ids, status="running", created_at=created,
        started_at=created + timedelta(seconds=1),
    )
    repo.save_run(running)
    terminal = VerificationRun(
        run_id=run_id, project_id="cli-project", revision="rev-cli",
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
    return QualityGateService(repo).evaluate(run_id, policy)


@pytest.mark.parametrize(
    ("outcomes", "expected_decision", "expected_exit"),
    [
        (["passed"], "passed", 0),
        (["passed", "failed"], "failed", 1),
        (["unknown"], "inconclusive", 2),
    ],
)
def test_cli_emits_status_payload_and_preserves_quality_exit_code(
    tmp_path, outcomes, expected_decision, expected_exit
):
    repo = JsonVerificationRepository(tmp_path)
    evaluation = create_evaluation(repo, "cli-run", outcomes)
    before = {
        str(path.relative_to(tmp_path)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in tmp_path.rglob("*.json")
    }
    stdout, stderr = io.StringIO(), io.StringIO()

    result = main(
        ["--run-id", "cli-run", "--repository", str(tmp_path)],
        stdout=stdout, stderr=stderr,
    )

    payload = json.loads(stdout.getvalue())
    after = {
        str(path.relative_to(tmp_path)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in tmp_path.rglob("*.json")
    }
    assert result == expected_exit
    assert payload["provenance"]["evaluation_id"] == evaluation.evaluation_id
    assert payload["conclusion"] == {
        "passed": "success", "failed": "failure", "inconclusive": "neutral"
    }[expected_decision]
    assert payload["exit_code"] == expected_exit
    assert stderr.getvalue() == ""
    assert before == after


def test_cli_uses_the_complete_requested_policy_snapshot(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    policy = QualityGatePolicy(
        policy_id="release", version="3", minimum_pass_rate=0.5,
        max_failed_cases=1, max_error_cases=0, max_skipped_cases=0,
    )
    create_evaluation(repo, "cli-run", ["passed", "failed"], policy)
    stdout, stderr = io.StringIO(), io.StringIO()

    result = main([
        "--run-id", "cli-run", "--repository", str(tmp_path),
        "--policy-id", "release", "--policy-version", "3",
        "--minimum-pass-rate", "0.5", "--max-failed-cases", "1",
    ], stdout=stdout, stderr=stderr)

    assert result == 0
    assert json.loads(stdout.getvalue())["policy"]["policy_id"] == "release"
    assert stderr.getvalue() == ""


def test_cli_reports_missing_evidence_with_a_distinct_operational_exit(tmp_path):
    stdout, stderr = io.StringIO(), io.StringIO()

    result = main(
        ["--run-id", "missing-run", "--repository", str(tmp_path)],
        stdout=stdout, stderr=stderr,
    )

    assert result == 3
    assert stdout.getvalue() == ""
    assert "missing-run" in stderr.getvalue()


def test_cli_pretty_output_is_valid_json(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    create_evaluation(repo, "cli-run", ["passed"])
    stdout = io.StringIO()

    result = main(
        ["--run-id", "cli-run", "--repository", str(tmp_path), "--pretty"],
        stdout=stdout, stderr=io.StringIO(),
    )

    assert result == 0
    assert "\n  " in stdout.getvalue()
    assert json.loads(stdout.getvalue())["status"] == "completed"

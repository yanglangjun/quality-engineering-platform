from datetime import datetime, timedelta, timezone
import hashlib

import pytest

from api_discovery.verification import (
    ArtifactRecord, FindingService, JsonVerificationRepository, QualityFeedbackService,
    QualityGatePolicy, QualityGateService, RepairTaskService, TestCaseResult,
    TestReport, VerificationRun,
)


BASE = datetime(2026, 12, 28, tzinfo=timezone.utc)


def save_quality_run(repo, run_id, revision, outcomes, offset):
    case_ids = tuple(f"case-{index}" for index in range(len(outcomes)))
    created = BASE + timedelta(minutes=offset)
    running = VerificationRun(
        run_id=run_id, project_id="feedback-project", revision=revision,
        case_ids=case_ids, status="running", created_at=created,
        started_at=created + timedelta(seconds=1),
    )
    repo.save_run(running)
    terminal = VerificationRun(
        run_id=run_id, project_id="feedback-project", revision=revision,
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


def test_timeline_combines_revision_gate_findings_and_repair_state(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    save_quality_run(repo, "feedback-run-a", "rev-a", ["passed", "failed"], 1)
    save_quality_run(repo, "feedback-run-b", "rev-b", ["passed", "passed"], 2)
    findings = FindingService(repo)
    findings.create(
        "feedback-finding", project_id="feedback-project", revision="rev-a",
        run_id="feedback-run-a", case_id="case-1", title="Regression",
        description="A case failed", severity="high", actor="qa",
    )
    findings.resolve("feedback-finding", actor="qa", resolution="Fixed")
    findings.reopen("feedback-finding", actor="qa", note="Seen again")
    repair = RepairTaskService(repo)
    repair.create_from_finding(
        "feedback-task", "feedback-finding", actor="qa",
        confirmed_facts=("case-1 failed",), acceptance_criteria=("case-1 passes",),
    )

    result = QualityFeedbackService(repo).timeline("feedback-project")
    assert [item.revision for item in result.revisions] == ["rev-b", "rev-a"]
    old = result.revisions[1]
    assert old.decision == "failed"
    assert old.finding_count == 1
    assert old.finding_status_counts == (("open", 1),)
    assert old.finding_severity_counts == (("high", 1),)
    assert old.finding_reopen_count == 1
    assert old.repair_task_count == 1
    assert old.repair_task_status_counts == (("open", 1),)
    assert old.verified_task_count == 0


def test_timeline_uses_latest_evaluation_per_revision_and_exact_policy(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    first = save_quality_run(repo, "feedback-run-old", "rev-a", ["passed", "failed"], 1)
    latest = save_quality_run(repo, "feedback-run-new", "rev-a", ["passed", "passed"], 2)
    alternate = QualityGatePolicy(policy_id="strict", version="2")
    QualityGateService(repo).evaluate("feedback-run-new", alternate)
    result = QualityFeedbackService(repo).timeline("feedback-project")
    assert len(result.revisions) == 1
    assert result.revisions[0].evaluation_id == latest.evaluation_id
    assert result.revisions[0].evaluation_id != first.evaluation_id
    strict = QualityFeedbackService(repo).timeline("feedback-project", policy=alternate)
    assert strict.revisions[0].evaluation_id != latest.evaluation_id


def test_timeline_is_project_scoped_and_limit_is_validated(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    save_quality_run(repo, "feedback-run-a", "rev-a", ["passed"], 1)
    service = QualityFeedbackService(repo)
    assert service.timeline("other-project").revisions == ()
    assert len(service.timeline("feedback-project", limit=1).revisions) == 1
    with pytest.raises(ValueError, match="limit"):
        service.timeline("feedback-project", limit=0)
    with pytest.raises(ValueError, match="project_id"):
        service.timeline("  ")


def test_timeline_does_not_mutate_persisted_records(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    save_quality_run(repo, "feedback-run-a", "rev-a", ["passed"], 1)
    before = {
        str(path.relative_to(tmp_path)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in tmp_path.rglob("*.json")
    }
    service = QualityFeedbackService(repo)
    first = service.timeline("feedback-project")
    second = service.timeline("feedback-project")
    after = {
        str(path.relative_to(tmp_path)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in tmp_path.rglob("*.json")
    }
    assert before == after
    assert first == second

def test_timeline_tracks_passed_repair_verification_for_source_revision(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    save_quality_run(repo, "feedback-source-run", "rev-source", ["failed"], 1)
    findings = FindingService(repo)
    findings.create(
        "verified-finding", project_id="feedback-project", revision="rev-source",
        run_id="feedback-source-run", case_id="case-0", title="Failure",
        description="A case failed", severity="critical", actor="qa",
    )
    repair = RepairTaskService(repo)
    repair.create_from_finding(
        "verified-task", "verified-finding", actor="qa",
        confirmed_facts=("case-0 failed",), acceptance_criteria=("case-0 passes",),
    )
    repair.claim("verified-task", actor="dev")
    repair.start("verified-task", actor="dev")
    repair.update_progress("verified-task", actor="dev", progress_percent=100)
    repair.link_fix_commit(
        "verified-task", "verified-fix", commit_sha="a" * 40,
        fix_revision="rev-fixed", actor="dev", description="Fix regression",
    )
    repair.submit_for_review("verified-task", actor="dev")
    save_quality_run(repo, "feedback-fix-run", "rev-fixed", ["passed"], 2)
    evaluation = repo.list_gate_evaluations("feedback-fix-run")[0]
    repair.record_regression_verification(
        "verified-fix", "verified-evidence", run_id="feedback-fix-run",
        evaluation_id=evaluation.evaluation_id, actor="qa",
    )
    repair.verify_work("verified-task", actor="qa", verification_id="verified-evidence")

    source = next(
        item for item in QualityFeedbackService(repo).timeline("feedback-project").revisions
        if item.revision == "rev-source"
    )
    assert source.repair_verification_decision_counts == (("passed", 1),)
    assert source.verified_task_count == 1
    assert source.repair_task_status_counts == (("verified", 1),)

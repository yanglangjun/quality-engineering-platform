from datetime import datetime, timedelta, timezone
import hashlib

import pytest

from api_discovery.verification import (
    ArtifactRecord, FindingService, JsonVerificationRepository, QualityGateService,
    RepairTaskService, TestCaseResult, TestReport, VerificationRun,
)
from api_discovery.verification.repository import VerificationRecordConflictError


NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)


def _task_repo(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    run = VerificationRun(
        run_id="source-run", project_id="repair-project", revision="rev-source",
        case_ids=("case-source",), status="running", created_at=NOW,
        started_at=NOW + timedelta(seconds=1),
    )
    repo.save_run(run)
    terminal = VerificationRun(
        run_id=run.run_id, project_id=run.project_id, revision=run.revision,
        case_ids=run.case_ids, status="failed", created_at=run.created_at,
        started_at=run.started_at, finished_at=NOW + timedelta(seconds=2),
        updated_at=NOW + timedelta(seconds=3),
    )
    repo.save_run(terminal, expected_updated_at=run.updated_at)
    repo.save_case_result(TestCaseResult(
        result_id="source-result", run_id=run.run_id, case_id="case-source", outcome="failed",
    ))
    FindingService(repo).create(
        "source-finding", project_id="repair-project", revision="rev-source",
        run_id="source-run", case_id="case-source", title="Regression",
        description="A required response field is missing.", severity="high", actor="tester",
    )
    task = RepairTaskService(repo).create_from_finding(
        "repair-task", "source-finding", actor="engineer",
        confirmed_facts=("required field missing",),
        acceptance_criteria=("same case passes on fix revision",),
    )
    return repo, task


def _gate_run(repo, *, run_id="fix-run", revision="rev-fix", outcome="passed", status="completed"):
    case_id = f"{run_id}-case"
    running = VerificationRun(
        run_id=run_id, project_id="repair-project", revision=revision,
        case_ids=(case_id,), status="running", created_at=NOW + timedelta(minutes=1),
        started_at=NOW + timedelta(minutes=1, seconds=1),
    )
    repo.save_run(running)
    terminal = VerificationRun(
        run_id=running.run_id, project_id=running.project_id, revision=running.revision,
        case_ids=running.case_ids, status=status, created_at=running.created_at,
        started_at=running.started_at, finished_at=NOW + timedelta(minutes=1, seconds=2),
        report_id=f"{run_id}-report", updated_at=NOW + timedelta(minutes=1, seconds=3),
    )
    repo.save_run(terminal, expected_updated_at=running.updated_at)
    repo.save_case_result(TestCaseResult(
        result_id=f"{run_id}-result", run_id=run_id, case_id=case_id, outcome=outcome,
    ))
    artifact = ArtifactRecord(
        artifact_id=f"{run_id}-artifact", run_id=run_id, kind="junit",
        relative_path=f"runs/{run_id}/junit.xml", media_type="application/xml",
        size_bytes=1, sha256=hashlib.sha256(run_id.encode()).hexdigest(),
    )
    repo.save_artifact(artifact)
    repo.save_report(TestReport(
        report_id=f"{run_id}-report", run_id=run_id,
        source_artifact_id=artifact.artifact_id, parser_version="1",
        counts={outcome: 1},
    ))
    return QualityGateService(repo).evaluate(run_id)


def _link(service):
    return service.link_fix_commit(
        "repair-task", "fix-link-1", commit_sha="a" * 40,
        fix_revision="rev-fix", actor="developer",
        description="Fix response DTO mapping",
    )


def test_fix_commit_is_linked_to_task_and_preserves_source_provenance(tmp_path):
    repo, task = _task_repo(tmp_path)
    service = RepairTaskService(repo)
    fix = _link(service)
    assert (fix.task_id, fix.finding_id, fix.project_id, fix.source_revision) == (
        task.task_id, task.finding_id, task.project_id, task.revision,
    )
    assert repo.load_fix_commit(fix.fix_id) == fix
    assert service.fix_commits(task.task_id) == (fix,)


@pytest.mark.parametrize("sha", ["abc", "g" * 40, "A" * 40, "a" * 64 + "a"])
def test_fix_commit_rejects_non_full_git_object_ids(tmp_path, sha):
    _, _ = _task_repo(tmp_path)
    service = RepairTaskService(JsonVerificationRepository(tmp_path))
    with pytest.raises(ValueError, match="commit_sha"):
        service.link_fix_commit(
            "repair-task", "invalid-fix", commit_sha=sha,
            fix_revision="rev-fix", actor="developer", description="fix",
        )


def test_regression_verification_records_passed_gate_without_closing_finding(tmp_path):
    repo, _ = _task_repo(tmp_path)
    service = RepairTaskService(repo)
    fix = _link(service)
    evaluation = _gate_run(repo)
    verification = service.record_regression_verification(
        fix.fix_id, "regression-1", run_id=evaluation.run_id,
        evaluation_id=evaluation.evaluation_id, actor="qa",
        note="Targeted regression suite passed",
    )
    assert verification.decision == "passed"
    assert verification.passed is True
    assert repo.load_repair_verification(verification.verification_id) == verification
    assert service.regression_verifications(fix.fix_id) == (verification,)
    finding = FindingService(repo).get("source-finding")
    assert (finding.status, finding.version) == ("open", 1)


@pytest.mark.parametrize(
    ("outcome", "status", "expected"),
    [("failed", "failed", "failed"), ("passed", "error", "inconclusive")],
)
def test_failed_or_inconclusive_gate_is_recorded_but_never_counts_as_pass(
    tmp_path, outcome, status, expected,
):
    repo, _ = _task_repo(tmp_path)
    service = RepairTaskService(repo)
    fix = _link(service)
    evaluation = _gate_run(repo, run_id="nonpass-run", outcome=outcome, status=status)
    assert evaluation.decision == expected
    verification = service.record_regression_verification(
        fix.fix_id, "nonpass-verification", run_id=evaluation.run_id,
        evaluation_id=evaluation.evaluation_id, actor="qa",
    )
    assert verification.decision == expected
    assert verification.passed is False


def test_regression_verification_rejects_wrong_revision_and_unmatched_evaluation(tmp_path):
    repo, _ = _task_repo(tmp_path)
    service = RepairTaskService(repo)
    fix = _link(service)
    other_eval = _gate_run(repo, run_id="other-revision-run", revision="rev-other")
    with pytest.raises(ValueError, match="regression run"):
        service.record_regression_verification(
            fix.fix_id, "wrong-revision", run_id=other_eval.run_id,
            evaluation_id=other_eval.evaluation_id, actor="qa",
        )
    right_eval = _gate_run(repo, run_id="right-run")
    with pytest.raises(ValueError, match="evaluation"):
        repo.save_repair_verification(
            __import__("api_discovery.verification.models", fromlist=["RepairVerificationRecord"]).RepairVerificationRecord(
                verification_id="mismatched-evaluation", fix_id=fix.fix_id,
                task_id=fix.task_id, finding_id=fix.finding_id,
                project_id=fix.project_id, source_revision=fix.source_revision,
                fix_revision=fix.fix_revision, run_id=right_eval.run_id,
                evaluation_id=other_eval.evaluation_id, decision=right_eval.decision,
                recorded_by="qa",
            )
        )


def test_fix_and_regression_records_are_immutable(tmp_path):
    repo, _ = _task_repo(tmp_path)
    service = RepairTaskService(repo)
    fix = _link(service)
    evaluation = _gate_run(repo)
    verification = service.record_regression_verification(
        fix.fix_id, "immutable-verification", run_id=evaluation.run_id,
        evaluation_id=evaluation.evaluation_id, actor="qa",
    )
    with pytest.raises(VerificationRecordConflictError):
        repo.save_fix_commit(fix)
    with pytest.raises(VerificationRecordConflictError):
        repo.save_repair_verification(verification)

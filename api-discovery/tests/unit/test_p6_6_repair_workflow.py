from datetime import datetime, timedelta, timezone
from dataclasses import replace
import hashlib
from concurrent.futures import ThreadPoolExecutor
import pytest
from api_discovery.verification import (
    ArtifactRecord, FindingService, JsonVerificationRepository, QualityGateService,
    RepairTaskService, TestCaseResult, TestReport, VerificationRun,
)
from api_discovery.verification.repository import VerificationRecordConflictError, VerificationRecordNotFoundError

NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)

def setup_task(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    run = VerificationRun(run_id="source-run", project_id="workflow-project", revision="source-rev",
        case_ids=("case-1",), status="running", created_at=NOW, started_at=NOW + timedelta(seconds=1))
    repo.save_run(run)
    repo.save_run(VerificationRun(run_id=run.run_id, project_id=run.project_id, revision=run.revision,
        case_ids=run.case_ids, status="failed", created_at=run.created_at, started_at=run.started_at,
        finished_at=NOW + timedelta(seconds=2), updated_at=NOW + timedelta(seconds=3)),
        expected_updated_at=run.updated_at)
    repo.save_case_result(TestCaseResult(result_id="source-result", run_id=run.run_id, case_id="case-1", outcome="failed"))
    FindingService(repo).create("source-finding", project_id="workflow-project", revision="source-rev",
        run_id="source-run", case_id="case-1", title="Broken behavior", description="Expected behavior is missing.", actor="qa")
    service = RepairTaskService(repo)
    service.create_from_finding("task-1", "source-finding", actor="qa",
        confirmed_facts=("case-1 failed",), acceptance_criteria=("case-1 passes on fix revision",))
    return repo, service

def create_fix(repo, service, *, outcome="passed", run_status="completed", fix_id="fix-1", verification_id="verification-1"):
    run = VerificationRun(run_id=f"{fix_id}-run", project_id="workflow-project", revision=f"{fix_id}-rev",
        case_ids=("fix-case",), status="running", created_at=NOW + timedelta(minutes=1),
        started_at=NOW + timedelta(minutes=1, seconds=1))
    repo.save_run(run)
    repo.save_run(VerificationRun(run_id=run.run_id, project_id=run.project_id, revision=run.revision,
        case_ids=run.case_ids, status=run_status, created_at=run.created_at, started_at=run.started_at,
        finished_at=NOW + timedelta(minutes=1, seconds=2), report_id=f"{fix_id}-report",
        updated_at=NOW + timedelta(minutes=1, seconds=3)), expected_updated_at=run.updated_at)
    repo.save_case_result(TestCaseResult(result_id=f"{fix_id}-result", run_id=run.run_id, case_id="fix-case", outcome=outcome))
    artifact = ArtifactRecord(artifact_id=f"{fix_id}-artifact", run_id=run.run_id, kind="junit",
        relative_path=f"runs/{fix_id}-run/junit.xml", media_type="application/xml", size_bytes=1,
        sha256=hashlib.sha256(b"fix").hexdigest())
    repo.save_artifact(artifact)
    repo.save_report(TestReport(report_id=f"{fix_id}-report", run_id=run.run_id,
        source_artifact_id=artifact.artifact_id, parser_version="1", counts={outcome: 1}))
    evaluation = QualityGateService(repo).evaluate(run.run_id)
    fix = service.link_fix_commit("task-1", fix_id, commit_sha=("a" if fix_id == "fix-1" else "b")*40, fix_revision=f"{fix_id}-rev",
        actor="developer", description="Implement repair")
    verification = service.record_regression_verification(fix.fix_id, verification_id,
        run_id=run.run_id, evaluation_id=evaluation.evaluation_id, actor="qa")
    return fix, verification

def create_passed_fix(repo, service):
    return create_fix(repo, service)

def test_workflow_full_lifecycle_is_auditable_and_does_not_resolve_finding(tmp_path):
    repo, service = setup_task(tmp_path)
    assert service.workflow("task-1").status == "open"
    assert service.claim("task-1", actor="dev").status == "claimed"
    assert service.start("task-1", actor="dev").status == "in_progress"
    service.update_progress("task-1", actor="dev", progress_percent=100)
    fix, verification = create_passed_fix(repo, service)
    review = service.submit_for_review("task-1", actor="dev", fix_id=fix.fix_id)
    assert review.status == "in_review"
    done = service.verify_work("task-1", actor="reviewer", verification_id=verification.verification_id)
    assert (done.status, done.progress_percent, done.verification_id) == ("verified", 100, verification.verification_id)
    events = repo.list_repair_task_events("task-1")
    assert [e.sequence for e in events] == list(range(1, len(events)+1))
    assert FindingService(repo).get("source-finding").status == "open"

def test_workflow_enforces_assignee_and_monotonic_progress(tmp_path):
    _, service = setup_task(tmp_path)
    service.claim("task-1", actor="dev")
    with pytest.raises(ValueError, match="assigned owner"):
        service.start("task-1", actor="other")
    service.start("task-1", actor="dev")
    with pytest.raises(ValueError, match="assigned owner"):
        service.update_progress("task-1", actor="other", progress_percent=10)
    service.update_progress("task-1", actor="dev", progress_percent=50)
    with pytest.raises(ValueError, match="backwards"):
        service.update_progress("task-1", actor="dev", progress_percent=40)

def test_block_resume_and_change_request_transitions(tmp_path):
    _, service = setup_task(tmp_path)
    service.claim("task-1", actor="dev")
    service.start("task-1", actor="dev")
    assert service.block("task-1", actor="dev", reason="Waiting on API").status == "blocked"
    assert service.resume("task-1", actor="dev").status == "in_progress"
    with pytest.raises(ValueError, match="reason"):
        service.request_changes("task-1", actor="reviewer", reason="")

def test_review_requires_fix_and_100_percent_progress(tmp_path):
    _, service = setup_task(tmp_path)
    service.claim("task-1", actor="dev")
    service.start("task-1", actor="dev")
    with pytest.raises(ValueError, match="linked fix commit"):
        service.submit_for_review("task-1", actor="dev")
    service.update_progress("task-1", actor="dev", progress_percent=100)
    with pytest.raises(VerificationRecordNotFoundError):
        service.submit_for_review("task-1", actor="dev", fix_id="unknown")

def test_review_changes_requested_returns_to_in_progress(tmp_path):
    repo, service = setup_task(tmp_path)
    service.claim("task-1", actor="dev")
    service.start("task-1", actor="dev")
    service.update_progress("task-1", actor="dev", progress_percent=100)
    fix, _ = create_passed_fix(repo, service)
    service.submit_for_review("task-1", actor="dev", fix_id=fix.fix_id)
    assert service.request_changes("task-1", actor="reviewer", reason="Add edge case").status == "in_progress"

def test_only_passed_regression_can_mark_workflow_verified(tmp_path):
    repo, service = setup_task(tmp_path)
    service.claim("task-1", actor="dev")
    service.start("task-1", actor="dev")
    service.update_progress("task-1", actor="dev", progress_percent=100)
    fix, failed_verification = create_fix(
        repo, service, outcome="failed", run_status="failed",
        fix_id="failed-fix", verification_id="failed-verification",
    )
    service.submit_for_review("task-1", actor="dev", fix_id=fix.fix_id)
    with pytest.raises(ValueError, match="passed regression"):
        service.verify_work("task-1", actor="reviewer", verification_id=failed_verification.verification_id)
    assert service.workflow("task-1").status == "in_review"


def test_changes_requested_can_be_resubmitted_with_a_new_fix(tmp_path):
    repo, service = setup_task(tmp_path)
    service.claim("task-1", actor="dev")
    service.start("task-1", actor="dev")
    service.update_progress("task-1", actor="dev", progress_percent=100)
    first_fix, _ = create_passed_fix(repo, service)
    service.submit_for_review("task-1", actor="dev", fix_id=first_fix.fix_id)
    service.request_changes("task-1", actor="reviewer", reason="Address edge case")
    second_fix, _ = create_fix(repo, service, fix_id="fix-2", verification_id="verification-2")
    resubmitted = service.submit_for_review("task-1", actor="dev", fix_id=second_fix.fix_id)
    assert (resubmitted.status, resubmitted.fix_id) == ("in_review", second_fix.fix_id)


def test_workflow_history_is_immutable_recoverable_and_project_scoped(tmp_path):
    repo, service = setup_task(tmp_path)
    service.claim("task-1", actor="dev")
    events = repo.list_repair_task_events("task-1")
    with pytest.raises(VerificationRecordConflictError):
        repo.append_repair_task_event(events[-1], expected_sequence=1)
    restored = RepairTaskService(JsonVerificationRepository(tmp_path))
    assert restored.workflow("task-1") == service.workflow("task-1")
    assert restored.list_workflows("workflow-project") == (service.workflow("task-1"),)
    assert restored.list_workflows("other-project") == ()

def test_concurrent_claims_have_exactly_one_winner(tmp_path):
    _, service = setup_task(tmp_path)
    def attempt(actor):
        try:
            service.claim("task-1", actor=actor)
            return "ok"
        except VerificationRecordConflictError:
            return "conflict"
    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(attempt, [f"dev-{i}" for i in range(8)]))
    assert outcomes.count("ok") == 1
    assert outcomes.count("conflict") == 7



def test_repository_rejects_empty_block_and_change_request_notes(tmp_path):
    repo, service = setup_task(tmp_path)
    service.claim("task-1", actor="dev")
    service.start("task-1", actor="dev")
    latest = repo.list_repair_task_events("task-1")[-1]
    invalid_block = replace(
        latest, event_id="direct-empty-block", sequence=latest.sequence + 1,
        event_type="blocked", status="blocked", note="",
    )
    event_files_before = len(list(repo.repair_task_events.glob("*.json")))
    with pytest.raises(ValueError, match="non-empty note"):
        repo.append_repair_task_event(invalid_block, expected_sequence=latest.sequence)
    assert repo.list_repair_task_events("task-1")[-1] == latest
    assert len(list(repo.repair_task_events.glob("*.json"))) == event_files_before

    service.update_progress("task-1", actor="dev", progress_percent=100)
    fix, _ = create_passed_fix(repo, service)
    service.submit_for_review("task-1", actor="dev", fix_id=fix.fix_id)
    latest = repo.list_repair_task_events("task-1")[-1]
    invalid_change_request = replace(
        latest, event_id="direct-empty-change-request", sequence=latest.sequence + 1,
        event_type="changes_requested", status="in_progress", actor="reviewer", note="   ",
    )
    event_files_before = len(list(repo.repair_task_events.glob("*.json")))
    with pytest.raises(ValueError, match="non-empty note"):
        repo.append_repair_task_event(invalid_change_request, expected_sequence=latest.sequence)
    assert repo.list_repair_task_events("task-1")[-1] == latest
    assert len(list(repo.repair_task_events.glob("*.json"))) == event_files_before

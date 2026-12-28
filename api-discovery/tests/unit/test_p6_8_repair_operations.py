from datetime import datetime, timedelta, timezone

import pytest

from api_discovery.verification import (
    FindingService, JsonVerificationRepository, RepairOperationsService,
    RepairTaskEvent, RepairTaskService, TestCaseResult, VerificationRun,
)

BASE = datetime.now(timezone.utc).replace(microsecond=0)


def make_task(tmp_path, *, project_id="ops-project", task_id="ops-task", severity="high"):
    repo = JsonVerificationRepository(tmp_path)
    run = VerificationRun(
        run_id=f"{task_id}-run", project_id=project_id, revision="rev-1",
        case_ids=("case-1",), status="running", created_at=BASE,
        started_at=BASE + timedelta(seconds=1),
    )
    repo.save_run(run)
    repo.save_run(VerificationRun(
        run_id=run.run_id, project_id=project_id, revision="rev-1",
        case_ids=run.case_ids, status="failed", created_at=BASE,
        started_at=run.started_at, finished_at=BASE + timedelta(seconds=2),
        updated_at=BASE + timedelta(seconds=3),
    ), expected_updated_at=run.updated_at)
    repo.save_case_result(TestCaseResult(
        result_id=f"{task_id}-result", run_id=run.run_id,
        case_id="case-1", outcome="failed",
    ))
    FindingService(repo).create(
        f"{task_id}-finding", project_id=project_id, revision="rev-1",
        run_id=run.run_id, case_id="case-1", title="Regression",
        description="A persisted case failed.", severity=severity, actor="qa",
    )
    service = RepairTaskService(repo)
    service.create_from_finding(
        task_id, f"{task_id}-finding", actor="qa",
        confirmed_facts=("case-1 failed",),
        acceptance_criteria=("case-1 passes",),
    )
    return repo, service


def append_event(repo, task_id, previous, *, event_type, status, actor, at, assignee="dev", progress=0, note="", fix_id=None):
    event = RepairTaskEvent(
        event_id=f"{task_id}-event-{previous.sequence + 1}", task_id=task_id,
        sequence=previous.sequence + 1, event_type=event_type, actor=actor,
        status=status, assignee=assignee, progress_percent=progress,
        note=note, fix_id=fix_id, occurred_at=at,
    )
    repo.append_repair_task_event(event, expected_sequence=previous.sequence)
    return event


def test_summary_derives_status_groups_and_durations_without_mutation(tmp_path):
    repo, _ = make_task(tmp_path)
    created = repo.list_repair_task_events("ops-task")[0]
    claim = append_event(repo, "ops-task", created, event_type="claimed", status="claimed",
                         actor="dev", at=created.occurred_at + timedelta(minutes=1))
    start = append_event(repo, "ops-task", claim, event_type="started", status="in_progress",
                         actor="dev", at=created.occurred_at + timedelta(minutes=2))
    blocked = append_event(repo, "ops-task", start, event_type="blocked", status="blocked",
                           actor="dev", at=created.occurred_at + timedelta(minutes=5), note="Waiting for dependency")
    resumed = append_event(repo, "ops-task", blocked, event_type="resumed", status="in_progress",
                           actor="dev", at=created.occurred_at + timedelta(minutes=8))
    final = append_event(repo, "ops-task", resumed, event_type="progress_updated", status="in_progress",
                         actor="dev", at=created.occurred_at + timedelta(minutes=12), progress=50)
    before = repo.list_repair_task_events("ops-task")
    summary = RepairOperationsService(repo).summary(
        "ops-project", as_of=created.occurred_at + timedelta(minutes=15), stale_after=timedelta(minutes=2),
    )
    entry = summary.tasks[0]
    assert (summary.total_tasks, summary.status_counts, summary.assignee_counts, summary.severity_counts) == (
        1, (("in_progress", 1),), (("dev", 1),), (("high", 1),),
    )
    assert entry.age_seconds == pytest.approx(15 * 60)
    assert entry.active_cycle_seconds == pytest.approx(10 * 60)
    assert entry.blocked_seconds == pytest.approx(3 * 60)
    assert entry.review_seconds == 0
    assert entry.stale is True
    assert summary.stale_task_ids == ("ops-task",)
    assert repo.list_repair_task_events("ops-task") == before
    assert repo.list_repair_task_events("ops-task")[-1] == final


def test_summary_is_project_scoped_and_validates_time_inputs(tmp_path):
    repo, _ = make_task(tmp_path)
    service = RepairOperationsService(repo)
    assert service.summary("other-project", as_of=BASE + timedelta(days=1)).total_tasks == 0
    with pytest.raises(ValueError, match="timezone-aware"):
        service.summary("ops-project", as_of=datetime(2026, 12, 21))
    with pytest.raises(ValueError, match="positive timedelta"):
        service.summary("ops-project", as_of=BASE + timedelta(days=1), stale_after=timedelta(0))
    with pytest.raises(ValueError, match="as_of cannot precede"):
        service.summary("ops-project", as_of=BASE - timedelta(seconds=1))


def test_review_interval_is_measured_from_immutable_events(tmp_path):
    repo, _ = make_task(tmp_path)
    created = repo.list_repair_task_events("ops-task")[0]
    claim = append_event(repo, "ops-task", created, event_type="claimed", status="claimed",
                         actor="dev", at=created.occurred_at + timedelta(minutes=1))
    start = append_event(repo, "ops-task", claim, event_type="started", status="in_progress",
                         actor="dev", at=created.occurred_at + timedelta(minutes=2))
    progress = append_event(repo, "ops-task", start, event_type="progress_updated", status="in_progress",
                            actor="dev", at=created.occurred_at + timedelta(minutes=3), progress=100)
    from api_discovery.verification import FixCommitRecord
    repo.save_fix_commit(FixCommitRecord(
        fix_id="ops-fix", task_id="ops-task", finding_id="ops-task-finding",
        project_id="ops-project", source_revision="rev-1", commit_sha="c" * 40,
        fix_revision="rev-2", description="Fix", linked_by="dev",
    ))
    review = append_event(repo, "ops-task", progress, event_type="submitted_for_review",
                          status="in_review", actor="dev", at=created.occurred_at + timedelta(minutes=4),
                          progress=100, fix_id="ops-fix")
    summary = RepairOperationsService(repo).summary(
        "ops-project", as_of=created.occurred_at + timedelta(minutes=9),
    )
    assert summary.tasks[0].review_seconds == pytest.approx(5 * 60)
    assert summary.total_review_seconds == pytest.approx(5 * 60)
    assert summary.tasks[0].lead_time_seconds is None
    assert summary.tasks[0].status == "in_review"
    assert repo.list_repair_task_events("ops-task")[-1] == review



def test_summary_uses_current_finding_severity_and_reopen_history(tmp_path):
    repo, _ = make_task(tmp_path)
    findings = FindingService(repo)
    findings.update_details("ops-task-finding", actor="qa", severity="critical")
    findings.resolve("ops-task-finding", actor="qa", resolution="Confirmed fixed")
    findings.reopen("ops-task-finding", actor="qa", note="Regression observed")
    summary = RepairOperationsService(repo).summary(
        "ops-project", as_of=BASE + timedelta(days=1),
    )
    entry = summary.tasks[0]
    assert entry.severity == "critical"
    assert entry.finding_reopen_count == 1

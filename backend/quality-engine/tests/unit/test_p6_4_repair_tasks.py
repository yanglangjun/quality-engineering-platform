from datetime import datetime, timedelta, timezone

import pytest

from api_discovery.verification import (
    FindingService, JsonVerificationRepository, RepairTaskRecord,
    RepairTaskService, TestCaseResult, VerificationRun,
)
from api_discovery.verification.repository import VerificationRecordConflictError


NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)


def _finding(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    run = VerificationRun(
        run_id="repair-run", project_id="repair-project", revision="rev-1",
        case_ids=("case-1",), status="running", created_at=NOW,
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
        result_id="repair-result", run_id=run.run_id, case_id="case-1", outcome="failed",
    ))
    FindingService(repo).create(
        "repair-finding", project_id="repair-project", revision="rev-1",
        run_id="repair-run", case_id="case-1", title="Response assertion failed",
        description="The response omitted the required field.", severity="high",
        actor="tester",
    )
    return repo


def test_repair_task_captures_finding_provenance_and_structured_analysis(tmp_path):
    repo = _finding(tmp_path)
    service = RepairTaskService(repo)
    task = service.create_from_finding(
        "task-1", "repair-finding", actor="engineer",
        confirmed_facts=("case-1 failed", "required field absent"),
        code_location_clues=("UserController#getUser",),
        root_cause_hypotheses=("DTO mapping omits the field",),
        hypothesis_confidence=0.7,
        fix_suggestions=("Review DTO mapping and serialization annotations",),
        acceptance_criteria=("case-1 passes on the target revision",),
        expected_finding_version=1,
    )
    assert task.finding_id == "repair-finding"
    assert (task.project_id, task.revision, task.run_id, task.case_id) == (
        "repair-project", "rev-1", "repair-run", "case-1",
    )
    assert task.confirmed_facts != task.root_cause_hypotheses
    assert task.hypothesis_confidence == 0.7
    assert repo.load_repair_task("task-1") == task
    assert service.list("repair-project") == (task,)


def test_repair_task_rejects_stale_finding_version_and_missing_acceptance(tmp_path):
    repo = _finding(tmp_path)
    findings = FindingService(repo)
    findings.acknowledge("repair-finding", actor="owner", expected_version=1)
    service = RepairTaskService(repo)
    with pytest.raises(VerificationRecordConflictError, match="version"):
        service.create_from_finding(
            "task-stale", "repair-finding", actor="engineer",
            confirmed_facts=("failure observed",),
            acceptance_criteria=("regression test passes",),
            expected_finding_version=1,
        )
    with pytest.raises(ValueError, match="acceptance criterion"):
        service.create_from_finding(
            "task-invalid", "repair-finding", actor="engineer",
            confirmed_facts=("failure observed",), acceptance_criteria=(),
        )


def test_repair_task_requires_explicit_confidence_for_hypotheses(tmp_path):
    service = RepairTaskService(_finding(tmp_path))
    with pytest.raises(ValueError, match="confidence"):
        service.create_from_finding(
            "task-hypothesis", "repair-finding", actor="engineer",
            confirmed_facts=("failure observed",),
            root_cause_hypotheses=("cache is stale",),
            acceptance_criteria=("regression test passes",),
        )


def test_repair_task_is_immutable_and_scoped_to_project(tmp_path):
    repo = _finding(tmp_path)
    service = RepairTaskService(repo)
    task = service.create_from_finding(
        "task-immutable", "repair-finding", actor="engineer",
        confirmed_facts=("failure observed",),
        acceptance_criteria=("regression test passes",),
    )
    with pytest.raises(VerificationRecordConflictError):
        repo.save_repair_task(task)
    assert service.list("other-project") == ()
    assert service.list("repair-project") == (task,)

from datetime import datetime, timezone
from hashlib import sha256
import json
import subprocess
from uuid import uuid4

import pytest

from qep.projects import ProjectRegistry
from qep.requirements import RequirementService
from qep.verification import VerificationTaskConflictError, VerificationTaskService


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def create_confirmed_requirement(engine, project_id):
    service = RequirementService(engine)
    draft = service.create(project_id, title="API", description="API behavior",
                           acceptance_criteria=["Returns a valid resource"])
    service.confirm(project_id, draft["requirement_id"], 1)
    return service.load_confirmed_snapshot(project_id, draft["requirement_id"], 1)


def create_task(engine, project_id, requirement):
    diff = "diff --git a/api.py b/api.py\n-old\n+new"
    change = {"diff_format": "git-unified-diff", "diff": diff,
              "diff_sha256": sha256(diff.encode()).hexdigest(),
              "changed_files": [{"path": "api.py", "status": "modified", "additions": 1, "deletions": 1}]}
    task = {"schema_version": 2, "task_id": uuid4().hex, "project_id": project_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "repository_url": "https://github.com/example/demo", "base_commit_sha": "a" * 40,
            "target_commit_sha": "b" * 40, "requirement_snapshot": requirement,
            "code_change": change, "status": "queued"}
    task["task_sha256"] = sha256(canonical(task)).hexdigest()
    return task


def test_postgresql_task_run_report_evidence_and_human_decision(postgres_engine, tmp_path):
    registry = ProjectRegistry(tmp_path / "registry", [tmp_path], engine=postgres_engine)
    root = tmp_path / "project"
    root.mkdir()
    subprocess.run(["git", "-C", str(root), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "config", "user.name", "QEP Test"], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.email", "qep@example.test"], check=True)
    (root / "README.md").write_text("project\\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "README.md"], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-m", "initial"], check=True, capture_output=True)
    project = registry.register(name="Task Test", path=str(root))
    requirement = create_confirmed_requirement(postgres_engine, project["id"])
    task = create_task(postgres_engine, project["id"], requirement)
    service = VerificationTaskService(postgres_engine)
    service.create(task)
    pending = service.pending_dispatches()
    assert len(pending) == 1 and pending[0]["task_id"] == task["task_id"]
    service.mark_dispatched(task["task_id"])
    assert service.pending_dispatches() == []
    run_id = uuid4().hex
    statuses = ["claimed", "prepared", "running", "completed"]
    events = []
    for sequence, status in enumerate(statuses, start=1):
        events.append({"schema_version": 2, "event_id": uuid4().hex, "task_id": task["task_id"],
                       "run_id": run_id, "sequence": sequence, "status": status,
                       "occurred_at": datetime.now(timezone.utc).isoformat(), "details": {}})
    report = {"task_id": task["task_id"], "run_id": run_id, "project_id": project["id"],
        "repository_url": task["repository_url"], "base_commit_sha": task["base_commit_sha"],
        "target_commit_sha": task["target_commit_sha"], "task_sha256": task["task_sha256"],
        "requirement_snapshot_sha256": requirement["content_sha256"],
        "diff_sha256": task["code_change"]["diff_sha256"], "execution_status": "completed",
        "verdict": "PASS", "test_verdict": "PASS", "summary": "All criteria verified.",
        "findings": [], "evidence": [{"file": "pytest", "detail": "3 tests passed"}],
        "agent": {"model": "test-model"}}
    synced = service.sync_execution(task["task_id"], events, report)
    assert synced["status"] == "completed"
    assert synced["verdict"] == "PASS"
    assert len(synced["events"]) == 4
    assert len(synced["runs"]) == 1
    assert synced["runs"][0]["run_id"] == run_id
    assert len(synced["human_decisions"]) == 0
    with pytest.raises(VerificationTaskConflictError):
        service.sync_execution(task["task_id"], events, {**report, "summary": "tampered"})
    accepted = service.append_decision(project["id"], task["task_id"],
        decision="accepted", actor="reviewer", note="")
    assert accepted["human_decision"] == "accepted"
    assert accepted["human_decisions"][0]["actor"] == "reviewer"



def test_retry_creates_a_new_run_without_changing_task_input(postgres_engine, tmp_path):
    registry = ProjectRegistry(tmp_path / "registry", [tmp_path], engine=postgres_engine)
    root = tmp_path / "retry-project"
    root.mkdir()
    subprocess.run(["git", "-C", str(root), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "config", "user.name", "QEP Test"], check=True)
    subprocess.run(["git", "-C", str(root), "config", "user.email", "qep@example.test"], check=True)
    (root / "README.md").write_text("project\\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "README.md"], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-m", "initial"], check=True, capture_output=True)
    project = registry.register(name="Retry Test", path=str(root))
    requirement = create_confirmed_requirement(postgres_engine, project["id"])
    task = create_task(postgres_engine, project["id"], requirement)
    service = VerificationTaskService(postgres_engine)
    service.create(task)

    def attempt(run_id, verdict, summary):
        statuses = ["claimed", "completed"]
        events = [
            {"schema_version": 2, "event_id": uuid4().hex, "task_id": task["task_id"],
             "run_id": run_id, "sequence": sequence, "status": status,
             "occurred_at": datetime.now(timezone.utc).isoformat(),
             "details": {"execution_status": "completed"} if status == "completed" else {}}
            for sequence, status in enumerate(statuses, start=1)
        ]
        report = {"task_id": task["task_id"], "run_id": run_id, "project_id": project["id"],
            "repository_url": task["repository_url"], "base_commit_sha": task["base_commit_sha"],
            "target_commit_sha": task["target_commit_sha"], "task_sha256": task["task_sha256"],
            "requirement_snapshot_sha256": requirement["content_sha256"],
            "diff_sha256": task["code_change"]["diff_sha256"], "execution_status": "completed",
            "verdict": verdict, "test_verdict": verdict, "summary": summary,
            "findings": [], "evidence": [{"file": "check", "detail": summary}],
            "agent": {"model": "test-model"}}
        return events, report

    first_events, first_report = attempt(uuid4().hex, "FAIL", "First run failed.")
    first = service.sync_execution(task["task_id"], first_events, first_report)
    assert first["status"] == "completed" and first["verdict"] == "FAIL"
    immutable_digest = first["task_sha256"]

    queued = service.retry(project["id"], task["task_id"])
    assert queued["status"] == "queued"
    assert queued["requested_attempt"] == 2
    assert queued["task_sha256"] == immutable_digest
    assert len(service.pending_dispatches()) == 1

    stale = service.sync_execution(task["task_id"], first_events, first_report)
    assert stale["status"] == "queued"

    second_events, second_report = attempt(uuid4().hex, "PASS", "Second run passed.")
    second = service.sync_execution(task["task_id"], second_events, second_report)
    assert second["status"] == "completed"
    assert second["requested_attempt"] == 2
    assert len(second["runs"]) == 2
    assert second["verdict"] == "PASS"
    assert second["report"]["summary"] == "Second run passed."

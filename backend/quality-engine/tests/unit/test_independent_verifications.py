from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
import json
from uuid import uuid4

import pytest

from api_discovery.verification import (
    IndependentVerificationRecord, JsonIndependentVerificationRepository,
    VerificationRecordConflictError,
)

NOW = datetime(2027, 1, 1, tzinfo=timezone.utc)
TASK_ID = "a" * 32


def task():
    requirement = {"requirement_id": "REQ-1", "version": "1", "title": "API",
                   "description": "Confirmed API behavior.", "acceptance_criteria": ["Returns data"]}
    requirement["content_sha256"] = sha256(json.dumps(requirement, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()
    diff = "diff --git a/api.py b/api.py\n-old\n+new"
    change = {"diff_format": "git-unified-diff", "diff": diff,
              "diff_sha256": sha256(diff.encode()).hexdigest(),
              "changed_files": [{"path": "api.py", "status": "modified", "additions": 1, "deletions": 1}]}
    value = {"schema_version": 2, "task_id": TASK_ID, "project_id": "project-1",
             "created_at": NOW.isoformat(), "repository_url": "https://github.com/example/demo",
             "base_commit_sha": "b" * 40, "target_commit_sha": "c" * 40,
             "requirement_snapshot": requirement, "code_change": change, "status": "queued"}
    value["task_sha256"] = sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()
    return value


def event(status="completed"):
    return {"schema_version": 1, "event_id": uuid4().hex, "task_id": TASK_ID,
            "status": status, "occurred_at": NOW.isoformat(),
            "details": {"execution_status": "completed", "test_verdict": "PASS"}}


def report():
    value = task()
    return {"task_id": TASK_ID, "project_id": value["project_id"],
            "repository_url": value["repository_url"], "base_commit_sha": value["base_commit_sha"],
            "target_commit_sha": value["target_commit_sha"], "task_sha256": value["task_sha256"],
            "requirement_snapshot_sha256": value["requirement_snapshot"]["content_sha256"],
            "diff_sha256": value["code_change"]["diff_sha256"],
            "execution_status": "completed", "test_verdict": "PASS", "verdict": "PASS",
            "summary": "Reviewed exact code change.", "findings": [], "evidence": [],
            "agent": {"model": "test-model"}}


def test_task_sync_persists_immutable_requirement_and_diff_snapshots(tmp_path):
    repo = JsonIndependentVerificationRepository(tmp_path)
    created = repo.sync_task(task(), [], None)
    assert created.task_status == "queued"
    assert created.verdict is None
    updated = repo.sync_task(task(), [event()], report())
    assert updated.task_status == "completed"
    assert updated.execution_status == "completed"
    assert updated.verdict == "PASS"
    assert updated.model_id == "test-model"
    assert updated.human_decision == "pending"
    loaded = repo.load(TASK_ID)
    assert loaded == updated
    assert loaded.requirement_snapshot["requirement_id"] == "REQ-1"
    assert loaded.code_change["diff_sha256"] == task()["code_change"]["diff_sha256"]
    assert loaded.task_sha256 == task()["task_sha256"]
    assert repo.list_for_project("project-1") == (loaded,)


def test_task_sync_is_idempotent_and_rejects_changed_snapshot_or_event_history(tmp_path):
    repo = JsonIndependentVerificationRepository(tmp_path)
    repo.sync_task(task(), [], None)
    item = event("running")
    first = repo.sync_task(task(), [item], None)
    again = repo.sync_task(task(), [item], None)
    assert again.task_events == first.task_events
    altered = task()
    altered["project_id"] = "another-project"
    with pytest.raises(VerificationRecordConflictError):
        repo.sync_task(altered, [item], None)
    with pytest.raises(VerificationRecordConflictError):
        repo.sync_task(task(), [], None)


def test_human_decisions_are_append_only_and_require_notes_for_negative_outcomes(tmp_path):
    repo = JsonIndependentVerificationRepository(tmp_path)
    repo.sync_task(task(), [event()], report())
    with pytest.raises(ValueError, match="require a note"):
        repo.append_decision(TASK_ID, decision="rejected", actor="reviewer", note="")
    accepted = repo.append_decision(TASK_ID, decision="accepted", actor="reviewer", note="")
    assert accepted.human_decision == "accepted"
    followed = repo.append_decision(TASK_ID, decision="accepted_with_follow_up",
                                    actor="reviewer", note="Address the finding.")
    assert followed.human_decision == "accepted_with_follow_up"
    assert len(followed.human_decisions) == 2
    assert repo.load(TASK_ID).human_decisions == followed.human_decisions


def test_record_rejects_invalid_commit_identity_and_verdict():
    value = task()
    with pytest.raises(ValueError, match="base_commit_sha"):
        IndependentVerificationRecord(
            verification_id=TASK_ID, task_id=TASK_ID, project_id=value["project_id"],
            repository_url=value["repository_url"], base_commit_sha="bad",
            target_commit_sha=value["target_commit_sha"], requirement_snapshot=value["requirement_snapshot"],
            code_change=value["code_change"], task_sha256=value["task_sha256"],
            created_at=NOW, updated_at=NOW,
        )
    valid = IndependentVerificationRecord(
        verification_id=TASK_ID, task_id=TASK_ID, project_id=value["project_id"],
        repository_url=value["repository_url"], base_commit_sha=value["base_commit_sha"],
        target_commit_sha=value["target_commit_sha"], requirement_snapshot=value["requirement_snapshot"],
        code_change=value["code_change"], task_sha256=value["task_sha256"],
        created_at=NOW, updated_at=NOW,
    )
    with pytest.raises(ValueError, match="verdict"):
        replace(valid, verdict="MAYBE")


def test_repository_detects_corrupt_record(tmp_path):
    repo = JsonIndependentVerificationRepository(tmp_path)
    repo.sync_task(task(), [], None)
    path = repo.records / (TASK_ID + ".json")
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="corrupt"):
        repo.load(TASK_ID)

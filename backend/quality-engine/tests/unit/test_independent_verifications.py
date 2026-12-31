from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
import json
from uuid import uuid4

import pytest

from api_discovery.verification import (
    IndependentVerificationRecord,
    JsonIndependentVerificationRepository,
    VerificationRecordConflictError,
)


NOW = datetime(2026, 12, 31, tzinfo=timezone.utc)
TASK_ID = "a" * 32
PROMPT = "Verify exact revision."


def task():
    return {
        "task_id": TASK_ID,
        "created_at": NOW.isoformat(),
        "repository_url": "https://github.com/example/demo",
        "branch": "main",
        "target_commit_sha": "b" * 40,
        "acceptance_prompt": PROMPT,
        "prompt_sha256": sha256(PROMPT.encode()).hexdigest(),
        "schema_version": 1,
        "status": "queued",
    }


def event(status="completed"):
    return {
        "schema_version": 1,
        "event_id": uuid4().hex,
        "task_id": TASK_ID,
        "status": status,
        "occurred_at": NOW.isoformat(),
        "details": {"execution_status": "completed", "test_verdict": "PASS_WITH_WARNINGS"},
    }


def report():
    return {
        "task_id": TASK_ID,
        "execution_status": "completed",
        "test_verdict": "PASS_WITH_WARNINGS",
        "summary": "Reviewed exact commit.",
        "findings": [{"severity": "low", "title": "Observation"}],
        "evidence": [],
        "agent": {"model": "test-model"},
    }


def test_task_sync_persists_immutable_snapshot_and_separate_verdict(tmp_path):
    repo = JsonIndependentVerificationRepository(tmp_path)
    created = repo.sync_task(task(), [], None, project_id="project-1")
    assert created.task_status == "queued"
    assert created.verdict is None
    event_record = event()
    updated = repo.sync_task(task(), [event_record], report(), project_id="project-1")
    assert updated.task_status == "completed"
    assert updated.execution_status == "completed"
    assert updated.verdict == "PASS_WITH_WARNINGS"
    assert updated.model_id == "test-model"
    assert updated.human_decision == "pending"
    loaded = repo.load(TASK_ID)
    assert loaded == updated
    assert loaded.acceptance_prompt == PROMPT
    assert loaded.prompt_sha256 == task()["prompt_sha256"]
    assert repo.list_for_project("project-1") == (loaded,)


def test_task_sync_is_idempotent_and_rejects_changed_prompt_or_event_history(tmp_path):
    repo = JsonIndependentVerificationRepository(tmp_path)
    repo.sync_task(task(), [], None, project_id=None)
    item = event("running")
    first = repo.sync_task(task(), [item], None, project_id=None)
    again = repo.sync_task(task(), [item], None, project_id=None)
    assert again.task_events == first.task_events
    altered = task()
    altered["acceptance_prompt"] = "changed"
    altered["prompt_sha256"] = sha256(b"changed").hexdigest()
    with pytest.raises(VerificationRecordConflictError):
        repo.sync_task(altered, [item], None, project_id=None)
    with pytest.raises(VerificationRecordConflictError):
        repo.sync_task(task(), [], None, project_id=None)


def test_human_decisions_are_append_only_and_require_notes_for_negative_outcomes(tmp_path):
    repo = JsonIndependentVerificationRepository(tmp_path)
    completed_event = event()
    repo.sync_task(task(), [completed_event], report(), project_id="project-1")
    with pytest.raises(ValueError, match="require a note"):
        repo.append_decision(TASK_ID, decision="rejected", actor="reviewer", note="")
    accepted = repo.append_decision(TASK_ID, decision="accepted", actor="reviewer", note="")
    assert accepted.human_decision == "accepted"
    followed = repo.append_decision(TASK_ID, decision="accepted_with_follow_up",
                                    actor="reviewer", note="Fix the low-severity issue.")
    assert followed.human_decision == "accepted_with_follow_up"
    assert len(followed.human_decisions) == 2
    assert repo.load(TASK_ID).human_decisions == followed.human_decisions


def test_sync_accepts_qe_monitor_test_verdict_field_when_creating_record(tmp_path):
    repo = JsonIndependentVerificationRepository(tmp_path)
    value = report()
    created = repo.sync_task(task(), [], value, project_id=None)
    assert created.verdict == "PASS_WITH_WARNINGS"
    assert created.report["test_verdict"] == "PASS_WITH_WARNINGS"


def test_record_rejects_prompt_hash_mismatch_and_invalid_verdict():
    value = task()
    with pytest.raises(ValueError, match="does not match"):
        IndependentVerificationRecord(
            verification_id=TASK_ID, task_id=TASK_ID, project_id=None,
            repository_url=value["repository_url"], branch=value["branch"],
            target_commit_sha=value["target_commit_sha"], acceptance_prompt=value["acceptance_prompt"],
            prompt_sha256="0" * 64, created_at=NOW, updated_at=NOW,
        )
    record = IndependentVerificationRecord(
        verification_id=TASK_ID, task_id=TASK_ID, project_id=None,
        repository_url=value["repository_url"], branch=value["branch"],
        target_commit_sha=value["target_commit_sha"], acceptance_prompt=value["acceptance_prompt"],
        prompt_sha256=value["prompt_sha256"], created_at=NOW, updated_at=NOW,
    )
    with pytest.raises(ValueError, match="verdict"):
        replace(record, verdict="MAYBE")


def test_repository_detects_corrupt_record(tmp_path):
    repo = JsonIndependentVerificationRepository(tmp_path)
    repo.sync_task(task(), [], None, project_id=None)
    path = repo.records / (TASK_ID + ".json")
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="corrupt"):
        repo.load(TASK_ID)

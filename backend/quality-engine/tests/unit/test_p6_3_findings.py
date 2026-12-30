
from datetime import datetime, timedelta, timezone
import hashlib

import pytest

from api_discovery.verification import (
    ArtifactRecord, FindingService, JsonVerificationRepository,
    TestCaseResult, VerificationRun,
)
from api_discovery.verification.repository import VerificationRecordConflictError


NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)


def _repo(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    running = VerificationRun(
        run_id="finding-run", project_id="finding-project", revision="rev-a",
        case_ids=("case-a",), status="running", created_at=NOW,
        started_at=NOW + timedelta(seconds=1),
    )
    repo.save_run(running)
    terminal = VerificationRun(
        run_id=running.run_id, project_id=running.project_id, revision=running.revision,
        case_ids=running.case_ids, status="failed", created_at=running.created_at,
        started_at=running.started_at, finished_at=NOW + timedelta(seconds=2),
        updated_at=NOW + timedelta(seconds=3),
    )
    repo.save_run(terminal, expected_updated_at=running.updated_at)
    repo.save_case_result(TestCaseResult(
        result_id="finding-result", run_id=running.run_id,
        case_id="case-a", outcome="failed",
    ))
    artifact = ArtifactRecord(
        artifact_id="finding-artifact", run_id=running.run_id, kind="junit",
        relative_path="runs/finding-run/junit.xml", media_type="application/xml",
        size_bytes=1, sha256=hashlib.sha256(b"x").hexdigest(),
    )
    repo.save_artifact(artifact)
    return repo


def test_finding_lifecycle_appends_auditable_events_and_projects_current_state(tmp_path):
    repo = _repo(tmp_path)
    service = FindingService(repo)
    created = service.create(
        "finding-1", project_id="finding-project", revision="rev-a",
        run_id="finding-run", case_id="case-a", title="Assertion regression",
        description="Expected response field is missing.", severity="high",
        evidence_artifact_ids=("finding-artifact",), actor="tester", note="Created from failed run",
    )
    assert (created.status, created.version, created.created_by) == ("open", 1, "tester")
    acknowledged = service.acknowledge("finding-1", actor="owner", note="Triaged", expected_version=1)
    assert (acknowledged.status, acknowledged.version) == ("acknowledged", 2)
    resolved = service.resolve("finding-1", actor="developer", resolution="Fixed in commit abc123", expected_version=2)
    assert (resolved.status, resolved.version, resolved.resolution) == ("resolved", 3, "Fixed in commit abc123")
    reopened = service.reopen("finding-1", actor="tester", note="Regression reproduced", expected_version=3)
    assert (reopened.status, reopened.version, reopened.resolution) == ("open", 4, None)
    events = service.events("finding-1")
    assert [item.event_type for item in events] == ["created", "acknowledged", "resolved", "reopened"]
    assert [item.sequence for item in events] == [1, 2, 3, 4]
    assert events[2].resolution == "Fixed in commit abc123"
    assert service.list("finding-project", status="open") == (reopened,)


def test_finding_rejects_invalid_transitions_and_stale_versions(tmp_path):
    service = FindingService(_repo(tmp_path))
    service.create(
        "finding-2", project_id="finding-project", revision="rev-a",
        run_id="finding-run", title="Failure", description="Details",
        actor="tester",
    )
    with pytest.raises(ValueError, match="transition"):
        service.reopen("finding-2", actor="tester")
    with pytest.raises(VerificationRecordConflictError, match="version"):
        service.acknowledge("finding-2", actor="owner", expected_version=9)
    service.acknowledge("finding-2", actor="owner", expected_version=1)
    with pytest.raises(ValueError, match="transition"):
        service.acknowledge("finding-2", actor="owner")


def test_finding_requires_matching_run_and_evidence_ownership(tmp_path):
    repo = _repo(tmp_path)
    service = FindingService(repo)
    with pytest.raises(ValueError, match="project/revision"):
        service.create(
            "finding-3", project_id="wrong", revision="rev-a", run_id="finding-run",
            title="Failure", description="Details", actor="tester",
        )
    other_run = VerificationRun(
        run_id="other-run", project_id="finding-project", revision="rev-a",
        case_ids=("other-case",), status="queued", created_at=NOW,
    )
    repo.save_run(other_run)
    other_artifact = ArtifactRecord(
        artifact_id="other-artifact", run_id="other-run", kind="junit",
        relative_path="runs/other-run/junit.xml", media_type="application/xml",
        size_bytes=1, sha256=hashlib.sha256(b"y").hexdigest(),
    )
    repo.save_artifact(other_artifact)
    with pytest.raises(ValueError, match="evidence artifact"):
        service.create(
            "finding-3", project_id="finding-project", revision="rev-a", run_id="finding-run",
            title="Failure", description="Details", evidence_artifact_ids=("other-artifact",),
            actor="tester",
        )


def test_finding_details_are_audited_and_resolution_requires_explanation(tmp_path):
    service = FindingService(_repo(tmp_path))
    service.create(
        "finding-4", project_id="finding-project", revision="rev-a",
        run_id="finding-run", title="Failure", description="Details", actor="tester",
    )
    updated = service.update_details(
        "finding-4", actor="owner", title="Confirmed regression", severity="critical",
        note="Impact assessed", expected_version=1,
    )
    assert updated.title == "Confirmed regression"
    assert updated.severity == "critical"
    assert service.events("finding-4")[-1].event_type == "updated"
    with pytest.raises(ValueError, match="resolution"):
        service.resolve("finding-4", actor="developer", resolution="")


def test_finding_event_history_is_immutable_and_update_after_resolve_preserves_resolution(tmp_path):
    service = FindingService(_repo(tmp_path))
    service.create(
        "finding-5", project_id="finding-project", revision="rev-a",
        run_id="finding-run", title="Failure", description="Details", actor="tester",
    )
    service.resolve("finding-5", actor="developer", resolution="Fixed")
    updated = service.update_details(
        "finding-5", actor="owner", description="Additional context",
        expected_version=2,
    )
    assert updated.status == "resolved"
    assert updated.resolution == "Fixed"
    assert [event.sequence for event in service.events("finding-5")] == [1, 2, 3]

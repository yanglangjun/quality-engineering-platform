from datetime import datetime, timedelta, timezone
import hashlib

import pytest

from api_discovery.verification import (
    ArtifactRecord, JsonVerificationRepository, QualityGatePolicy,
    QualityGateService, QualityGatePolicy, QualityHistoryService, TestCaseResult, TestReport,
    VerificationRun,
)


NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)


def _save_run(repo, run_id, revision, outcomes, offset):
    case_ids = tuple(f"case-{i}" for i in range(len(outcomes)))
    created = NOW + timedelta(minutes=offset)
    running = VerificationRun(
        run_id=run_id, project_id="project-history", revision=revision,
        case_ids=case_ids, status="running", created_at=created,
        started_at=created + timedelta(seconds=1),
    )
    repo.save_run(running)
    terminal = VerificationRun(
        run_id=run_id, project_id="project-history", revision=revision,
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
        size_bytes=1, sha256=hashlib.sha256(b"x").hexdigest(),
    )
    repo.save_artifact(artifact)
    repo.save_report(TestReport(
        report_id=f"report-{run_id}", run_id=run_id,
        source_artifact_id=artifact.artifact_id, parser_version="1", counts=counts,
    ))
    return QualityGateService(repo).evaluate(run_id)


def test_history_is_project_scoped_policy_scoped_and_newest_first(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    first = _save_run(repo, "run-old", "rev-a", ["passed", "passed"], 1)
    second = _save_run(repo, "run-new", "rev-b", ["passed", "failed"], 2)
    alt_policy = QualityGatePolicy(policy_id="strict-alt", version="2")
    QualityGateService(repo).evaluate("run-new", alt_policy)
    service = QualityHistoryService(repo)
    entries = service.history("project-history")
    assert [item.run_id for item in entries] == ["run-new", "run-old"]
    assert entries[0].evaluation_id == second.evaluation_id
    assert entries[1].evaluation_id == first.evaluation_id
    assert service.history("other-project") == ()
    assert service.history("project-history", limit=1) == (entries[0],)
    assert service.history("project-history", policy=alt_policy)[0].run_id == "run-new"


def test_revision_comparison_reports_metric_and_case_regressions(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    _save_run(repo, "run-base", "rev-a", ["passed", "passed", "failed"], 1)
    _save_run(repo, "run-target", "rev-b", ["passed", "failed", "passed"], 2)
    result = QualityHistoryService(repo).compare_revisions(
        "project-history", "rev-a", "rev-b"
    )
    assert result.base.revision == "rev-a"
    assert result.target.revision == "rev-b"
    assert result.pass_rate_delta == pytest.approx(0.0)
    assert result.decision_changed is False
    assert result.count_deltas == (("failed", 0), ("passed", 0))
    assert result.regressed_case_ids == ("case-1",)
    assert result.improved_case_ids == ("case-2",)
    assert result.compared_case_count == 3


def test_revision_comparison_rejects_missing_or_same_revision(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    _save_run(repo, "run-base", "rev-a", ["passed"], 1)
    service = QualityHistoryService(repo)
    with pytest.raises(ValueError, match="must differ"):
        service.compare_revisions("project-history", "rev-a", "rev-a")
    with pytest.raises(ValueError, match="no quality-gate history"):
        service.compare_revisions("project-history", "rev-a", "rev-missing")


@pytest.mark.parametrize("limit", [0, -1, True, 1.5])
def test_history_rejects_invalid_limit(tmp_path, limit):
    with pytest.raises(ValueError, match="limit"):
        QualityHistoryService(JsonVerificationRepository(tmp_path)).history(
            "project-history", limit=limit
        )


def test_history_does_not_mix_same_policy_version_with_different_thresholds(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    _save_run(repo, "run-policy", "rev-a", ["passed", "failed"], 1)
    service = QualityGateService(repo)
    permissive = QualityGatePolicy(
        policy_id="shared", version="1", minimum_pass_rate=0.5,
        max_failed_cases=1,
    )
    strict = QualityGatePolicy(
        policy_id="shared", version="1", minimum_pass_rate=1.0,
        max_failed_cases=0,
    )
    service.evaluate("run-policy", permissive)
    service.evaluate("run-policy", strict)
    history = QualityHistoryService(repo)
    assert history.history("project-history", policy=permissive)[0].policy == permissive
    assert history.history("project-history", policy=strict)[0].policy == strict
    assert history.history("project-history", policy=permissive)[0].evaluation_id != history.history("project-history", policy=strict)[0].evaluation_id

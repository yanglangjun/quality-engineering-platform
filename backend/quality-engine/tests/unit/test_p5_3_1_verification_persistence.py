from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from threading import Barrier
import hashlib
import json

import pytest

from api_discovery.execution import ExecutionStatus
from api_discovery.verification import (
    ArtifactRecord, ExecutionRecord, JsonVerificationRepository,
    TestCaseResult, TestReport, VerificationRecordConflictError,
    VerificationRun,
)

NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)
DIGEST = hashlib.sha256(b"report").hexdigest()


def run(**kw):
    values = dict(run_id="run-1", project_id="ruoyi", revision="a" * 40,
                  case_ids=("case-1", "case-2"), created_at=NOW)
    values.update(kw)
    return VerificationRun(**values)


def artifact(**kw):
    values = dict(artifact_id="artifact-1", run_id="run-1", kind="junit",
                  relative_path="runs/run-1/junit.xml", media_type="application/xml",
                  size_bytes=6, sha256=DIGEST, created_at=NOW)
    values.update(kw)
    return ArtifactRecord(**values)


def execution(**kw):
    values = dict(execution_id="exec-1", run_id="run-1", executor_kind="docker",
                  command=("pytest", "-q"), process_status=ExecutionStatus.SUCCEEDED,
                  started_at=NOW, finished_at=NOW + timedelta(seconds=2),
                  duration_seconds=2, exit_code=0)
    values.update(kw)
    return ExecutionRecord(**values)


def test_run_round_trip_and_project_listing(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    original = run()
    repo.save_run(original)
    assert repo.load_run("run-1") == original
    assert repo.list_runs("ruoyi") == (original,)
    assert repo.list_runs("other") == ()


def test_run_lifecycle_and_terminal_immutability(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    queued = run()
    repo.save_run(queued)
    running = replace(queued, status="running", started_at=NOW + timedelta(seconds=1),
                      updated_at=NOW + timedelta(seconds=1))
    repo.save_run(running, expected_updated_at=queued.updated_at)
    completed = replace(running, status="completed",
                        finished_at=NOW + timedelta(seconds=3),
                        updated_at=NOW + timedelta(seconds=3))
    repo.save_run(completed, expected_updated_at=running.updated_at)
    with pytest.raises(VerificationRecordConflictError, match="terminal"):
        repo.save_run(replace(completed, diagnostics=("late",),
                              updated_at=NOW + timedelta(seconds=4)),
                      expected_updated_at=completed.updated_at)


def test_run_optimistic_concurrency_allows_exactly_one_writer(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    original = run()
    repo.save_run(original)
    barrier = Barrier(12)
    next_time = NOW + timedelta(seconds=1)

    def update(i):
        candidate = replace(original, status="running", started_at=next_time,
                            diagnostics=(f"writer-{i}",), updated_at=next_time)
        barrier.wait(timeout=5)
        try:
            repo.save_run(candidate, expected_updated_at=original.updated_at)
            return "saved"
        except VerificationRecordConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=12) as pool:
        outcomes = list(pool.map(update, range(12)))
    assert outcomes.count("saved") == 1
    assert outcomes.count("conflict") == 11


def test_immutable_records_round_trip_and_relationships(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    repo.save_run(run())
    repo.save_execution(execution())
    repo.save_artifact(artifact(execution_id="exec-1"))
    result = TestCaseResult("result-1", "run-1", "case-1", "passed", 0.2)
    repo.save_case_result(result)
    second = TestCaseResult("result-2", "run-1", "case-2", "unknown")
    repo.save_case_result(second)
    report = TestReport("report-1", "run-1", "artifact-1", "1.0",
                        {"passed": 1, "unknown": 1}, parsed_at=NOW)
    repo.save_report(report)
    assert repo.load_execution("exec-1") == execution()
    assert repo.load_artifact("artifact-1") == artifact(execution_id="exec-1")
    assert repo.load_case_result("result-1") == result
    assert repo.load_report("report-1") == report
    assert repo.list_case_results("run-1") == (result, second)


def test_immutable_record_cannot_be_overwritten(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    repo.save_run(run())
    repo.save_execution(execution())
    with pytest.raises(VerificationRecordConflictError):
        repo.save_execution(replace(execution(), stdout="changed"))


@pytest.mark.parametrize("bad", ["../escape", "/tmp/escape", "nested/id", ".", ".."])
def test_repository_rejects_unsafe_ids(tmp_path, bad):
    repo = JsonVerificationRepository(tmp_path)
    with pytest.raises(ValueError):
        repo.load_run(bad)


def test_repository_rejects_corrupt_and_unsupported_records(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    repo.save_run(run())
    path = repo.runs / "run-1.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="corrupt"):
        repo.load_run("run-1")
    path.write_text(json.dumps({"format_version": 99, "record": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="format version"):
        repo.load_run("run-1")


def test_repository_rejects_record_identity_mismatch(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    repo.save_run(run())
    path = repo.runs / "run-1.json"
    payload = json.loads(path.read_text())
    payload["record"]["run_id"] = "run-2"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="ID does not match"):
        repo.load_run("run-1")


def test_case_result_must_reference_selected_case(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    repo.save_run(run())
    result = TestCaseResult("result-x", "run-1", "not-selected", "passed")
    with pytest.raises(ValueError, match="not selected"):
        repo.save_case_result(result)


def test_execution_requires_existing_run(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    with pytest.raises(FileNotFoundError):
        repo.save_execution(execution())


def test_report_requires_artifact_from_same_run(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    repo.save_run(run())
    with pytest.raises(FileNotFoundError):
        repo.save_report(TestReport("report-1", "run-1", "missing", "1", {}))


@pytest.mark.parametrize("path", ["../secret", "/tmp/file", "a/../../b", "C:/temp/x", "a//b"])
def test_artifact_rejects_unsafe_relative_path(path):
    with pytest.raises(ValueError, match="relative_path"):
        artifact(relative_path=path)


def test_models_reject_invalid_lifecycle_and_process_outcome():
    with pytest.raises(ValueError, match="terminal run"):
        run(status="completed")
    with pytest.raises(ValueError, match="exit_code"):
        execution(process_status=ExecutionStatus.SUCCEEDED, exit_code=1)
    with pytest.raises(ValueError, match="outcome"):
        TestCaseResult("r", "run-1", "case-1", "pass")


def test_report_counts_are_non_negative_and_restricted():
    with pytest.raises(ValueError, match="non-negative"):
        TestReport("report-1", "run-1", "artifact-1", "1", {"passed": -1})
    with pytest.raises(ValueError, match="unsupported"):
        TestReport("report-1", "run-1", "artifact-1", "1", {"flaky": 1})

def test_run_repository_rejects_skipping_running_state(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    queued = run()
    repo.save_run(queued)
    completed = replace(queued, status="completed", started_at=NOW + timedelta(seconds=1),
                        finished_at=NOW + timedelta(seconds=2),
                        updated_at=NOW + timedelta(seconds=2))
    with pytest.raises(VerificationRecordConflictError, match="state transition"):
        repo.save_run(completed, expected_updated_at=queued.updated_at)

def test_report_counts_must_match_persisted_case_results(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    repo.save_run(run())
    repo.save_artifact(artifact())
    repo.save_case_result(TestCaseResult("result-1", "run-1", "case-1", "passed"))
    repo.save_case_result(TestCaseResult("result-2", "run-1", "case-2", "failed"))
    report = TestReport("report-1", "run-1", "artifact-1", "1.0", {"passed": 2})
    with pytest.raises(ValueError, match="do not reconcile"):
        repo.save_report(report)


def test_duplicate_case_result_is_rejected_even_with_different_result_id(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    repo.save_run(run())
    repo.save_case_result(TestCaseResult("result-a", "run-1", "case-1", "passed"))
    with pytest.raises(VerificationRecordConflictError, match="already exists"):
        repo.save_case_result(TestCaseResult("result-b", "run-1", "case-1", "failed"))


def test_report_reconciliation_requires_exact_selected_case_set(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    repo.save_run(run())
    repo.save_artifact(artifact())
    repo.save_case_result(TestCaseResult("result-a", "run-1", "case-1", "passed"))
    repo.save_case_result(TestCaseResult("result-b", "run-1", "case-2", "failed"))
    # Counts match, but a duplicated case identity must not be able to stand in
    # for the missing selected case. The public API rejects the duplicate first.
    with pytest.raises(VerificationRecordConflictError):
        repo.save_case_result(TestCaseResult("result-c", "run-1", "case-1", "failed"))
    report = TestReport("report-1", "run-1", "artifact-1", "1.0",
                        {"passed": 1, "failed": 1})
    assert repo.save_report(report).exists()


@pytest.mark.parametrize("bad", ["abc", b"abc", 123])
def test_string_collections_reject_non_iterable_string_values(bad):
    with pytest.raises(ValueError, match="iterable of strings"):
        run(case_ids=bad)


def test_execution_command_rejects_bare_string():
    with pytest.raises(ValueError, match="iterable of strings"):
        execution(command="pytest")


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), True])
def test_execution_duration_must_be_finite_non_boolean_number(bad):
    with pytest.raises(ValueError, match="finite non-negative"):
        execution(duration_seconds=bad)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), True])
def test_case_result_duration_must_be_finite_non_boolean_number(bad):
    with pytest.raises(ValueError, match="finite non-negative"):
        TestCaseResult("result-x", "run-1", "case-1", "passed", duration_seconds=bad)


@pytest.mark.parametrize("bad", [True, False, 0.0, "0"])
def test_execution_exit_code_must_be_integer_not_boolean(bad):
    with pytest.raises(ValueError, match="exit_code"):
        execution(exit_code=bad)


def test_concurrent_case_result_writers_allow_exactly_one(tmp_path):
    repo = JsonVerificationRepository(tmp_path)
    repo.save_run(run())
    barrier = Barrier(16)

    def write(i):
        candidate = TestCaseResult(f"result-{i}", "run-1", "case-1", "passed")
        barrier.wait(timeout=5)
        try:
            repo.save_case_result(candidate)
            return "saved"
        except VerificationRecordConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=16) as pool:
        outcomes = list(pool.map(write, range(16)))
    assert outcomes.count("saved") == 1
    assert outcomes.count("conflict") == 15
    persisted = repo.list_case_results("run-1")
    assert len(persisted) == 1
    assert persisted[0].case_id == "case-1"

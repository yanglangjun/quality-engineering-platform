from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256

import pytest

from api_discovery.execution.models import ExecutionStatus
from api_discovery.verification import (
    ArtifactRecord, ExecutionRecord, JUnitParser, JUnitReportError,
    JsonVerificationRepository, VerificationResultReconciliationService,
    VerificationRun,
)

NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)


def xml_case(run_id, case_id, outcome="pass", *, time="0.25"):
    marker = {
        "pass": "",
        "failure": '<failure message="assertion failed">expected 200, got 500</failure>',
        "error": '<error message="request crashed">stack trace</error>',
        "skipped": '<skipped message="not applicable"/>',
    }[outcome]
    return f'<testcase classname="http_runner" name="test_http_case[{run_id}::{case_id}]" time="{time}">{marker}</testcase>'


def suite(run_id="run-1", cases=("case-1", "case-2"), *, tests=None):
    body = "".join(xml_case(run_id, case) for case in cases)
    count = len(cases) if tests is None else tests
    return f'<testsuite name="pytest" tests="{count}">{body}</testsuite>'.encode()


def parser():
    return JUnitParser()


@pytest.mark.parametrize(
    ("kind", "expected"),
    [("pass", "passed"), ("failure", "failed"), ("error", "error"), ("skipped", "skipped")],
)
def test_parser_maps_pytest_outcomes_by_exact_run_manifest_identity(kind, expected):
    parsed = parser().parse(
        f'<testsuite>{xml_case("run-1", "case-1", kind)}</testsuite>'.encode(),
        run_id="run-1", case_ids=("case-1",),
    )
    assert parsed.structurally_valid
    assert parsed.cases[0].outcome == expected
    assert parsed.cases[0].report_identity == "run-1::case-1"
    assert parsed.cases[0].duration_seconds == 0.25


def test_parser_supports_testsuites_root_and_multiple_suites():
    data = (
        f'<testsuites><testsuite tests="1">{xml_case("run-1", "case-1")}</testsuite>'
        f'<testsuite tests="1">{xml_case("run-1", "case-2", "failure")}</testsuite></testsuites>'
    ).encode()
    parsed = parser().parse(data, run_id="run-1", case_ids=("case-1", "case-2"))
    assert parsed.structurally_valid
    assert [item.outcome for item in parsed.cases] == ["passed", "failed"]


def test_parser_marks_duplicate_unknown_and_missing_identities_unknown():
    duplicate = xml_case("run-1", "case-1") + xml_case("run-1", "case-1")
    foreign = xml_case("other-run", "case-2")
    data = f"<testsuite>{duplicate}{foreign}</testsuite>".encode()
    parsed = parser().parse(data, run_id="run-1", case_ids=("case-1", "case-2"))
    assert not parsed.structurally_valid
    assert [item.outcome for item in parsed.cases] == ["unknown", "unknown"]
    assert any("duplicate" in item for item in parsed.diagnostics)
    assert any("missing" in item for item in parsed.diagnostics)
    assert any("identity" in item for item in parsed.diagnostics)


@pytest.mark.parametrize("data", [
    b"not xml",
    b"<testsuites/>",
    b"<testsuite><testcase></testsuite>",
    b'<!DOCTYPE testsuite [<!ENTITY x "boom">]><testsuite>&x;</testsuite>',
    b'<!ENTITY x "boom"><testsuite/>',
    b"<html/>",
])
def test_parser_rejects_malformed_unsupported_and_entity_xml(data):
    with pytest.raises(JUnitReportError):
        parser().parse(data, run_id="run-1", case_ids=("case-1",))


def test_parser_rejects_oversized_and_deep_xml():
    with pytest.raises(JUnitReportError, match="16 MiB"):
        parser().parse(b" " * (16 * 1024 * 1024 + 1), run_id="run-1", case_ids=("case-1",))
    deep = ("<testsuites>" + "<x>" * 70 + "</x>" * 70 + "</testsuites>").encode()
    with pytest.raises(JUnitReportError, match="nesting-depth"):
        parser().parse(deep, run_id="run-1", case_ids=("case-1",))


def test_parser_rejects_invalid_duration_and_inconsistent_suite_count():
    data = (
        f'<testsuite tests="9">{xml_case("run-1", "case-1", time="NaN")}</testsuite>'
    ).encode()
    parsed = parser().parse(data, run_id="run-1", case_ids=("case-1",))
    assert not parsed.structurally_valid
    assert parsed.cases[0].outcome == "unknown"
    assert any("duration" in item for item in parsed.diagnostics)
    assert any("count" in item for item in parsed.diagnostics)


def _running_repository(tmp_path, *, status=ExecutionStatus.SUCCEEDED, case_ids=("case-1", "case-2")):
    repo = JsonVerificationRepository(tmp_path / "records")
    queued = VerificationRun(
        run_id="run-1", project_id="project-1", revision="rev-1",
        case_ids=case_ids, created_at=NOW,
    )
    repo.save_run(queued)
    started = NOW + timedelta(seconds=1)
    running = replace(queued, status="running", started_at=started,
                      execution_id="run-1-execution", updated_at=started)
    repo.save_run(running, expected_updated_at=queued.updated_at)
    exit_code = 0 if status is ExecutionStatus.SUCCEEDED else (2 if status is ExecutionStatus.FAILED else None)
    execution = ExecutionRecord(
        execution_id="run-1-execution", run_id="run-1", executor_kind="docker",
        command=("python", "-m", "pytest"), process_status=status,
        started_at=started, finished_at=started + timedelta(seconds=1),
        duration_seconds=1, exit_code=exit_code,
    )
    repo.save_execution(execution)
    artifact_root = tmp_path / "artifacts"
    artifact_root.mkdir()
    return repo, artifact_root


def _save_junit(repo, artifact_root, data):
    directory = artifact_root / "run-1"
    directory.mkdir(exist_ok=True)
    path = directory / "junit.xml"
    path.write_bytes(data)
    artifact = ArtifactRecord(
        artifact_id="artifact-junit", run_id="run-1", kind="junit",
        relative_path="run-1/junit.xml", media_type="application/xml",
        size_bytes=len(data), sha256=sha256(data).hexdigest(),
        execution_id="run-1-execution",
    )
    repo.save_artifact(artifact)
    return artifact


def _reconciler(repo, artifact_root):
    return VerificationResultReconciliationService(repository=repo, artifact_root=artifact_root)


def test_reconciliation_marks_all_passed_report_completed_and_persists_records(tmp_path):
    repo, root = _running_repository(tmp_path)
    _save_junit(repo, root, suite())
    run = _reconciler(repo, root).reconcile(
        run_id="run-1", execution_id="run-1-execution", junit_artifact_id="artifact-junit",
    )
    assert run.status == "completed"
    assert run.report_id
    assert {item.outcome for item in repo.list_case_results("run-1")} == {"passed"}
    report = repo.load_report(run.report_id)
    assert report.counts == {"passed": 2}
    assert report.source_artifact_id == "artifact-junit"


def test_reconciliation_failure_outcomes_override_successful_process_exit(tmp_path):
    repo, root = _running_repository(tmp_path)
    data = (
        f'<testsuite tests="2">{xml_case("run-1", "case-1", "failure")}'
        f'{xml_case("run-1", "case-2")}</testsuite>'
    ).encode()
    _save_junit(repo, root, data)
    run = _reconciler(repo, root).reconcile(
        run_id="run-1", execution_id="run-1-execution", junit_artifact_id="artifact-junit",
    )
    assert run.status == "failed"
    assert {item.outcome for item in repo.list_case_results("run-1")} == {"failed", "passed"}


def test_reconciliation_nonzero_process_with_all_pass_report_is_error(tmp_path):
    repo, root = _running_repository(tmp_path, status=ExecutionStatus.FAILED)
    _save_junit(repo, root, suite())
    run = _reconciler(repo, root).reconcile(
        run_id="run-1", execution_id="run-1-execution", junit_artifact_id="artifact-junit",
    )
    assert run.status == "error"
    assert {item.outcome for item in repo.list_case_results("run-1")} == {"passed"}


def test_missing_report_creates_unknown_results_and_error_run(tmp_path):
    repo, root = _running_repository(tmp_path)
    run = _reconciler(repo, root).reconcile(
        run_id="run-1", execution_id="run-1-execution", junit_artifact_id=None,
    )
    assert run.status == "error"
    assert run.report_id is None
    assert {item.outcome for item in repo.list_case_results("run-1")} == {"unknown"}


def test_malformed_report_is_retained_as_diagnostic_report_without_false_pass(tmp_path):
    repo, root = _running_repository(tmp_path)
    _save_junit(repo, root, b"<testsuite><broken></testsuite>")
    run = _reconciler(repo, root).reconcile(
        run_id="run-1", execution_id="run-1-execution", junit_artifact_id="artifact-junit",
    )
    assert run.status == "error"
    assert {item.outcome for item in repo.list_case_results("run-1")} == {"unknown"}
    assert repo.load_report(run.report_id).counts == {"unknown": 2}


@pytest.mark.parametrize(
    ("process_status", "expected"),
    [(ExecutionStatus.TIMED_OUT, "timed_out"), (ExecutionStatus.CANCELLED, "cancelled")],
)
def test_timeout_and_cancellation_are_not_overridden_by_partial_report(tmp_path, process_status, expected):
    repo, root = _running_repository(tmp_path, status=process_status)
    partial = f'<testsuite tests="1">{xml_case("run-1", "case-1")}</testsuite>'.encode()
    _save_junit(repo, root, partial)
    run = _reconciler(repo, root).reconcile(
        run_id="run-1", execution_id="run-1-execution", junit_artifact_id="artifact-junit",
    )
    assert run.status == expected
    assert {item.outcome for item in repo.list_case_results("run-1")} == {"passed", "unknown"}


def test_reconciliation_rejects_artifact_from_another_run(tmp_path):
    repo, root = _running_repository(tmp_path)
    _save_junit(repo, root, suite())
    with pytest.raises(FileNotFoundError):
        _reconciler(repo, root).reconcile(
            run_id="run-1", execution_id="run-1-execution", junit_artifact_id="missing",
        )


def test_reconciliation_cannot_be_replayed_after_terminal_transition(tmp_path):
    repo, root = _running_repository(tmp_path)
    _save_junit(repo, root, suite())
    service = _reconciler(repo, root)
    service.reconcile(run_id="run-1", execution_id="run-1-execution",
                      junit_artifact_id="artifact-junit")
    with pytest.raises(ValueError, match="matching running"):
        service.reconcile(run_id="run-1", execution_id="run-1-execution",
                          junit_artifact_id="artifact-junit")

def test_suite_level_error_and_summary_count_mismatch_downgrade_all_cases(tmp_path):
    data = (
        '<testsuite tests="2" errors="1">'
        + xml_case("run-1", "case-1")
        + xml_case("run-1", "case-2")
        + '<error message="fixture setup failed">setup failed</error>'
        + '</testsuite>'
    ).encode()
    parsed = parser().parse(data, run_id="run-1", case_ids=("case-1", "case-2"))
    assert not parsed.structurally_valid
    assert [item.outcome for item in parsed.cases] == ["unknown", "unknown"]
    assert any("suite-level error" in item for item in parsed.diagnostics)
    assert any("errors count" in item for item in parsed.diagnostics)


def test_reconciliation_rejects_symlinked_artifact_path(tmp_path):
    repo, root = _running_repository(tmp_path)
    directory = root / "run-1"
    directory.mkdir()
    outside = tmp_path / "outside.xml"
    data = suite()
    outside.write_bytes(data)
    (directory / "junit.xml").symlink_to(outside)
    artifact = ArtifactRecord(
        artifact_id="artifact-junit", run_id="run-1", kind="junit",
        relative_path="run-1/junit.xml", media_type="application/xml",
        size_bytes=len(data), sha256=sha256(data).hexdigest(),
        execution_id="run-1-execution",
    )
    repo.save_artifact(artifact)
    run = _reconciler(repo, root).reconcile(
        run_id="run-1", execution_id="run-1-execution", junit_artifact_id="artifact-junit",
    )
    assert run.status == "error"
    assert {item.outcome for item in repo.list_case_results("run-1")} == {"unknown"}

@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be"])
def test_parser_rejects_non_utf8_encoded_dtd_entity_payload(encoding):
    payload = '<!DOCTYPE testsuite [<!ENTITY x "expanded">]><testsuite>&x;</testsuite>'.encode(encoding)
    with pytest.raises(JUnitReportError, match="UTF-8"):
        parser().parse(payload, run_id="run-1", case_ids=("case-1",))


@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be"])
def test_parser_rejects_bomless_utf16_even_without_entity_declarations(encoding):
    payload = '<testsuite><testcase name="test[run-1::case-1]"/></testsuite>'.encode(encoding)
    with pytest.raises(JUnitReportError, match="UTF-8"):
        parser().parse(payload, run_id="run-1", case_ids=("case-1",))

def test_nonzero_process_with_failure_report_closes_run_as_failed(tmp_path):
    repo, root = _running_repository(tmp_path, status=ExecutionStatus.FAILED)
    data = (
        f'<testsuite tests="2">{xml_case("run-1", "case-1", "failure")}'
        f'{xml_case("run-1", "case-2")}</testsuite>'
    ).encode()
    _save_junit(repo, root, data)
    run = _reconciler(repo, root).reconcile(
        run_id="run-1", execution_id="run-1-execution", junit_artifact_id="artifact-junit",
    )
    assert run.status == "failed"


def test_reconciliation_rejects_artifact_hash_mismatch(tmp_path):
    repo, root = _running_repository(tmp_path)
    _save_junit(repo, root, suite())
    original = (root / "run-1/junit.xml").read_bytes()
    (root / "run-1/junit.xml").write_bytes(original.replace(b"case-1", b"case-X", 1))
    run = _reconciler(repo, root).reconcile(
        run_id="run-1", execution_id="run-1-execution", junit_artifact_id="artifact-junit",
    )
    assert run.status == "error"
    assert {item.outcome for item in repo.list_case_results("run-1")} == {"unknown"}

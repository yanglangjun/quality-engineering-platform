from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from api_discovery.execution.models import ExecutionResult, ExecutionStatus
from api_discovery.test_assets.models import TestAssertion, TestCase, TestStep
from api_discovery.test_assets.repository import JsonTestAssetRepository
from api_discovery.verification.dispatch import _case_fingerprint
from api_discovery.verification import (
    HttpWorkloadPolicy, JsonVerificationRepository, VerificationDispatchService,
)


class FakeExecutor:
    def __init__(self, status=ExecutionStatus.SUCCEEDED, stdout="ok", stderr=""):
        self.status = status
        self.stdout = stdout
        self.stderr = stderr
        self.request = None

    def execute(self, request, *, cancel_event=None):
        self.request = request
        now = datetime.now(timezone.utc)
        if self.status is ExecutionStatus.FAILED:
            exit_code = 2
        elif self.status is ExecutionStatus.SUCCEEDED:
            exit_code = 0
        else:
            exit_code = None
        return ExecutionResult(
            execution_id=request.execution_id, status=self.status,
            started_at=now, finished_at=now, duration_seconds=0.01,
            exit_code=exit_code, stdout=self.stdout, stderr=self.stderr,
        )


def _case(repo: JsonTestAssetRepository, *, secret=False):
    now = datetime.now(timezone.utc)
    headers = {"Authorization": {"secret_env": "QE_TEST_TOKEN"}} if secret else {}
    case = TestCase(
        case_id="case-1", project_id="project-1", scenario_id="scenario-1",
        name="health check", objective="verify health endpoint",
        steps=(TestStep(
            step_id="step-1", kind="http_request", name="GET health",
            config={"method": "GET", "path": "/health", "headers": headers},
        ),),
        assertions=(TestAssertion(
            assertion_id="assert-1", actual="status_code",
            operator="equals", expected=200,
        ),),
        status="approved", created_at=now, updated_at=now,
    )
    repo.save_case(case)
    return case


def _service(tmp_path, executor, *, secret_resolver=None, executor_kind="fake", network_targets=None):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    assets = JsonTestAssetRepository(tmp_path / "assets")
    records = JsonVerificationRepository(tmp_path / "records")
    service = VerificationDispatchService(
        executor=executor, executor_kind=executor_kind,
        test_assets=assets, verification_records=records,
        workspace_root=workspace, artifact_root=tmp_path / "artifacts",
        secret_resolver=secret_resolver, network_targets=network_targets,
    )
    return service, assets, records, workspace


def _policy():
    return HttpWorkloadPolicy(
        base_url="http://service.test", allowed_hosts=("service.test",),
    )


def test_dispatch_uses_fixed_runner_and_persists_execution_and_artifacts(tmp_path):
    executor = FakeExecutor()
    service, assets, records, workspace = _service(tmp_path, executor)
    _case(assets)
    result = service.dispatch(
        run_id="run-1", project_id="project-1", revision="abc123",
        case_ids=("case-1",), policy=_policy(),
    )

    assert executor.request.command[:3] == (
        "python", "-m", "pytest",
    )
    assert executor.request.run_id == "run-1"
    assert executor.request.command[3] == (
        "/workspace/.workspace/verification-workloads/run-1/http_runner.py"
    )
    assert "PYTHONPATH" not in executor.request.environment
    runner = workspace / ".workspace/verification-workloads/run-1/http_runner.py"
    source_runner = __import__(
        "api_discovery.verification.dispatch", fromlist=["__file__"]
    ).__file__.replace("dispatch.py", "http_runner.py")
    assert runner.read_bytes() == __import__("pathlib").Path(source_runner).read_bytes()
    assert executor.request.command[-1].endswith("/junit.xml")
    assert executor.request.environment["QE_MANIFEST_PATH"].endswith("/manifest.json")
    assert result.run.status == "running"
    assert result.run.execution_id == "run-1-execution"
    execution = records.load_execution("run-1-execution")
    assert execution.process_status is ExecutionStatus.SUCCEEDED
    artifacts = records.list_artifacts("run-1")
    assert {item.kind for item in artifacts} == {"manifest", "stdout", "stderr"}
    assert {item.artifact_id for item in artifacts} == set(execution.artifact_ids)
    assert all(item.execution_id == execution.execution_id for item in artifacts)
    manifest = (workspace / ".workspace/verification-workloads/run-1/manifest.json").read_text()
    assert '"case_id":"case-1"' in manifest


def test_dispatch_redacts_secret_from_persisted_execution_and_artifacts(tmp_path):
    secret = "top-secret-value"
    executor = FakeExecutor(stdout=f"sent {secret}", stderr=f"error {secret}")
    service, assets, records, _ = _service(
        tmp_path, executor, secret_resolver=lambda name: secret,
    )
    _case(assets, secret=True)
    result = service.dispatch(
        run_id="run-secret", project_id="project-1", revision="abc123",
        case_ids=("case-1",), policy=_policy(),
    )
    record = records.load_execution("run-secret-execution")
    assert secret not in record.stdout + record.stderr
    assert secret not in repr(record.command)
    assert secret not in repr(executor.request.command)
    assert executor.request.environment["QE_TEST_TOKEN"] == secret
    for artifact in result.artifacts:
        assert secret.encode() not in (tmp_path / "artifacts" / artifact.relative_path).read_bytes()


def test_nonzero_process_is_persisted_and_run_is_not_marked_passed(tmp_path):
    executor = FakeExecutor(status=ExecutionStatus.FAILED, stdout="failed")
    service, assets, records, _ = _service(tmp_path, executor)
    _case(assets)
    result = service.dispatch(
        run_id="run-failed", project_id="project-1", revision="abc123",
        case_ids=("case-1",), policy=_policy(),
    )
    # A non-zero pytest exit may represent assertion failures. The run
    # remains open until JUnit reconciliation records case outcomes.
    assert result.run.status == "running"
    assert result.run.finished_at is None
    assert result.run.execution_id == "run-failed-execution"
    assert records.load_execution("run-failed-execution").exit_code == 2


def test_dispatch_rejects_missing_secret_resolver_before_execution(tmp_path):
    executor = FakeExecutor()
    service, assets, records, _ = _service(tmp_path, executor)
    _case(assets, secret=True)
    try:
        service.dispatch(
            run_id="run-no-secret", project_id="project-1", revision="abc123",
            case_ids=("case-1",), policy=_policy(),
        )
    except ValueError as exc:
        assert "no secret resolver" in str(exc)
    else:
        raise AssertionError("expected missing secret resolver to fail")
    assert executor.request is None
    assert records.list_runs("project-1") == ()



def test_dispatch_rejects_long_run_id_before_persisting_run(tmp_path):
    executor = FakeExecutor()
    service, assets, records, _ = _service(tmp_path, executor)
    _case(assets)
    try:
        service.dispatch(
            run_id="r" + "a" * 127, project_id="project-1", revision="abc123",
            case_ids=("case-1",), policy=_policy(),
        )
    except ValueError as exc:
        assert "1-118 character" in str(exc)
    else:
        raise AssertionError("expected long run_id to be rejected")
    assert records.list_runs("project-1") == ()
    assert executor.request is None


def test_dispatch_rejects_workspace_run_directory_symlink(tmp_path):
    executor = FakeExecutor()
    service, assets, records, workspace = _service(tmp_path, executor)
    _case(assets)
    outside = tmp_path / "outside"
    outside.mkdir()
    link_parent = workspace / ".workspace"
    link_parent.mkdir()
    (link_parent / "verification-workloads").symlink_to(outside, target_is_directory=True)
    try:
        service.dispatch(
            run_id="run-symlink", project_id="project-1", revision="abc123",
            case_ids=("case-1",), policy=_policy(),
        )
    except ValueError as exc:
        assert "symlink" in str(exc)
    else:
        raise AssertionError("expected workspace symlink to be rejected")
    assert executor.request is None
    assert not (outside / "run-symlink").exists()



def test_docker_dispatch_requires_explicit_network_targets_before_run(tmp_path):
    executor = FakeExecutor()
    service, assets, records, _ = _service(
        tmp_path, executor, executor_kind="docker",
    )
    _case(assets)
    try:
        service.dispatch(
            run_id="docker-no-targets", project_id="project-1", revision="abc123",
            case_ids=("case-1",), policy=_policy(),
        )
    except ValueError as exc:
        assert "controlled network targets" in str(exc)
    else:
        raise AssertionError("expected Docker dispatch without network targets to fail")
    assert executor.request is None
    assert records.list_runs("project-1") == ()



def test_network_target_aliases_accept_valid_lowercase_dns_names(tmp_path):
    valid_aliases = (
        "localhost",
        "service.test",
        "api.internal.example",
        "a" * 63 + ".test",
    )
    for index, alias in enumerate(valid_aliases):
        root = tmp_path / f"valid-{index}"
        root.mkdir()
        _service(
            root, FakeExecutor(), executor_kind="docker",
            network_targets={alias: "a" * 64},
        )


def test_network_target_aliases_reject_invalid_dns_names(tmp_path):
    invalid_aliases = (
        "",
        "Service.test",
        "-service.test",
        "service-.test",
        "service..test",
        "service.test.",
        "service_test",
        "a" * 64 + ".test",
        "a" * 250 + ".test",
    )
    for index, alias in enumerate(invalid_aliases):
        root = tmp_path / f"invalid-{index}"
        root.mkdir()
        try:
            _service(
                root, FakeExecutor(), executor_kind="docker",
                network_targets={alias: "a" * 64},
            )
        except ValueError as exc:
            assert "valid lowercase DNS hostnames" in str(exc)
        else:
            raise AssertionError(f"expected invalid DNS alias to be rejected: {alias!r}")

def test_dispatch_passes_only_platform_configured_network_targets(tmp_path):
    executor = FakeExecutor()
    target_id = "a" * 64
    service, assets, records, _ = _service(
        tmp_path, executor, executor_kind="docker",
        network_targets={"service.test": target_id},
    )
    _case(assets)
    result = service.dispatch(
        run_id="docker-target", project_id="project-1", revision="abc123",
        case_ids=("case-1",), policy=_policy(),
    )
    assert executor.request.network_targets == {"service.test": target_id}
    assert result.run.status == "running"


def test_dispatch_rejects_unmapped_allowed_host_before_run(tmp_path):
    executor = FakeExecutor()
    service, assets, records, _ = _service(
        tmp_path, executor, executor_kind="docker",
        network_targets={"other.test": "a" * 64},
    )
    _case(assets)
    try:
        service.dispatch(
            run_id="docker-host-mismatch", project_id="project-1", revision="abc123",
            case_ids=("case-1",), policy=_policy(),
        )
    except ValueError as exc:
        assert "every allowed HTTP host" in str(exc)
    else:
        raise AssertionError("expected unmapped allowed host to fail")
    assert executor.request is None
    assert records.list_runs("project-1") == ()


def test_dispatch_rejects_preexisting_junit_symlink_before_execution(tmp_path):
    executor = FakeExecutor()
    service, assets, records, workspace = _service(tmp_path, executor)
    _case(assets)
    run_dir = workspace / ".workspace/verification-workloads/run-report-link"
    run_dir.mkdir(parents=True)
    external = tmp_path / "external.txt"
    external.write_text("DO NOT OVERWRITE")
    (run_dir / "junit.xml").symlink_to(external)

    try:
        service.dispatch(
            run_id="run-report-link", project_id="project-1", revision="abc123",
            case_ids=("case-1",), policy=_policy(),
        )
    except ValueError as exc:
        assert "report path" in str(exc)
    else:
        raise AssertionError("expected pre-existing JUnit symlink to be rejected")

    assert executor.request is None
    assert records.list_runs("project-1") == ()
    assert external.read_text() == "DO NOT OVERWRITE"
    assert records.list_artifacts("run-report-link") == ()


def test_dispatch_rejects_preexisting_junit_fifo_before_execution(tmp_path):
    import os

    executor = FakeExecutor()
    service, assets, records, workspace = _service(tmp_path, executor)
    _case(assets)
    run_dir = workspace / ".workspace/verification-workloads/run-report-fifo"
    run_dir.mkdir(parents=True)
    os.mkfifo(run_dir / "junit.xml")

    try:
        service.dispatch(
            run_id="run-report-fifo", project_id="project-1", revision="abc123",
            case_ids=("case-1",), policy=_policy(),
        )
    except ValueError as exc:
        assert "report path" in str(exc)
    else:
        raise AssertionError("expected pre-existing JUnit FIFO to be rejected")

    assert executor.request is None
    assert records.list_runs("project-1") == ()


def test_dispatch_redacts_secret_from_executor_error_message(tmp_path):
    secret = "error-secret-value"

    class ErrorExecutor(FakeExecutor):
        def execute(self, request, *, cancel_event=None):
            self.request = request
            now = datetime.now(timezone.utc)
            return ExecutionResult(
                execution_id=request.execution_id, status=ExecutionStatus.ERROR,
                started_at=now, finished_at=now, duration_seconds=0.01,
                error_type="RuntimeError", error_message=f"failed with {secret}",
            )

    executor = ErrorExecutor()
    service, assets, records, _ = _service(
        tmp_path, executor, secret_resolver=lambda name: secret,
    )
    _case(assets, secret=True)
    result = service.dispatch(
        run_id="run-error-secret", project_id="project-1", revision="abc123",
        case_ids=("case-1",), policy=_policy(),
    )
    record = records.load_execution("run-error-secret-execution")
    # Dispatch persists the process error but leaves terminal run-state
    # ownership to JUnit reconciliation, just like every other process outcome.
    assert result.run.status == "running"
    assert result.run.finished_at is None
    assert record.process_status is ExecutionStatus.ERROR
    assert secret not in (record.error_message or "")
    assert "[REDACTED]" in (record.error_message or "")

def test_dispatch_rejects_preexisting_runner_symlink_before_execution(tmp_path):
    executor = FakeExecutor()
    service, assets, records, workspace = _service(tmp_path, executor)
    _case(assets)
    run_dir = workspace / ".workspace/verification-workloads/run-runner-link"
    run_dir.mkdir(parents=True)
    external = tmp_path / "external-runner.py"
    external.write_text("raise RuntimeError('must not be used')")
    (run_dir / "http_runner.py").symlink_to(external)

    try:
        service.dispatch(
            run_id="run-runner-link", project_id="project-1", revision="abc123",
            case_ids=("case-1",), policy=_policy(),
        )
    except ValueError as exc:
        assert "runner path" in str(exc)
    else:
        raise AssertionError("expected pre-existing runner symlink to be rejected")

    assert executor.request is None
    assert records.list_runs("project-1") == ()
    assert external.read_text() == "raise RuntimeError('must not be used')"



def test_dispatch_rejects_partial_plan_linkage_before_workspace_setup(tmp_path):
    executor = FakeExecutor()
    service, assets, records, workspace = _service(tmp_path, executor)
    _case(assets)

    try:
        service.dispatch(
            run_id="run-partial-linkage", project_id="project-1", revision="abc123",
            case_ids=("case-1",), policy=_policy(), diff_id="diff-1",
        )
    except ValueError as exc:
        assert "must be provided together" in str(exc)
    else:
        raise AssertionError("expected incomplete plan linkage to be rejected")

    workload_root = workspace / ".workspace" / "verification-workloads"
    assert not workload_root.exists()
    assert records.list_runs("project-1") == ()
    assert records.list_artifacts("run-partial-linkage") == ()
    assert executor.request is None



@pytest.mark.parametrize(
    "overrides",
    [
        {"attempt_number": 0},
        {"attempt_number": -1},
        {"attempt_number": True},
        {"attempt_number": "1"},
        {"triggered_by": ""},
        {"triggered_by": "   "},
        {"triggered_by": 123},
        {"plan_id": ""},
        {"plan_id": "../x"},
        {"plan_id": 123},
        {"diff_id": ""},
        {"diff_id": "../x"},
        {"diff_id": 123},
    ],
)
def test_dispatch_rejects_invalid_plan_linkage_before_workspace_setup(tmp_path, overrides):
    executor = FakeExecutor()
    service, assets, records, workspace = _service(tmp_path, executor)
    _case(assets)
    linkage = {
        "plan_id": "plan-1",
        "diff_id": "diff-1",
        "attempt_number": 1,
        "triggered_by": "release-owner",
    }
    linkage.update(overrides)

    with pytest.raises(ValueError):
        service.dispatch(
            run_id="run-invalid-linkage", project_id="project-1", revision="abc123",
            case_ids=("case-1",), policy=_policy(), **linkage,
        )

    workload_root = workspace / ".workspace" / "verification-workloads"
    assert not workload_root.exists()
    assert records.list_runs("project-1") == ()
    assert records.list_artifacts("run-invalid-linkage") == ()
    assert executor.request is None

@pytest.mark.parametrize("change", ["definition", "approval"])
def test_plan_fingerprint_is_revalidated_before_workspace_setup(tmp_path, change):
    executor = FakeExecutor()
    service, assets, records, workspace = _service(tmp_path, executor)
    original = _case(assets)
    expected = {
        original.case_id: {
            "updated_at": original.updated_at.isoformat(),
            "sha256": _case_fingerprint(original),
        }
    }
    if change == "definition":
        changed = replace(
            original, name="Changed after plan",
            updated_at=original.updated_at + timedelta(seconds=1),
        )
    else:
        changed = replace(
            original, status="draft",
            updated_at=original.updated_at + timedelta(seconds=1),
        )
    assets.save_case(changed, expected_updated_at=original.updated_at)

    with pytest.raises(ValueError, match="fingerprint changed"):
        service.dispatch(
            run_id="run-stale-plan", project_id="project-1", revision="abc123",
            case_ids=("case-1",), policy=_policy(),
            plan_id="plan-1", diff_id="diff-1", attempt_number=1,
            triggered_by="release-owner", expected_case_fingerprints=expected,
        )

    assert not (workspace / ".workspace").exists()
    assert records.list_runs("project-1") == ()
    assert records.list_artifacts("run-stale-plan") == ()
    assert executor.request is None


def test_expected_fingerprints_must_match_selected_case_ids(tmp_path):
    executor = FakeExecutor()
    service, assets, records, workspace = _service(tmp_path, executor)
    _case(assets)

    with pytest.raises(ValueError, match="exactly match"):
        service.dispatch(
            run_id="run-wrong-fingerprint-set", project_id="project-1",
            revision="abc123", case_ids=("case-1",), policy=_policy(),
            plan_id="plan-1", diff_id="diff-1", attempt_number=1,
            triggered_by="release-owner", expected_case_fingerprints={},
        )

    assert not (workspace / ".workspace").exists()
    assert records.list_runs("project-1") == ()
    assert executor.request is None

def test_matching_plan_fingerprint_allows_dispatch(tmp_path):
    executor = FakeExecutor()
    service, assets, records, _ = _service(tmp_path, executor)
    case = _case(assets)
    expected = {
        case.case_id: {
            "updated_at": case.updated_at.isoformat(),
            "sha256": _case_fingerprint(case),
        }
    }

    result = service.dispatch(
        run_id="run-current-plan", project_id="project-1", revision="abc123",
        case_ids=("case-1",), policy=_policy(),
        plan_id="plan-1", diff_id="diff-1", attempt_number=1,
        triggered_by="release-owner", expected_case_fingerprints=expected,
    )

    assert result.run.status == "running"
    assert result.run.plan_id == "plan-1"
    assert result.run.attempt_number == 1
    assert executor.request is not None
    assert records.load_run("run-current-plan").diff_id == "diff-1"


from datetime import datetime, timezone
from pathlib import Path

import pytest

from api_discovery.execution.models import ExecutionResult, ExecutionStatus
from api_discovery.test_assets.models import TestAssertion, TestCase, TestStep
from api_discovery.test_assets.repository import JsonTestAssetRepository
from api_discovery.verification import (
    HttpWorkloadPolicy,
    JsonVerificationRepository,
    VerificationDispatchService,
    VerificationResultReconciliationService,
    VerificationRunService,
)


class ReportExecutor:
    """Exercise the real platform runner dispatch/reconciliation boundary."""

    def __init__(self, outcome="passed", status=ExecutionStatus.SUCCEEDED):
        self.outcome = outcome
        self.status = status

    def execute(self, request, *, cancel_event=None):
        run_id = request.execution_id.removesuffix("-execution")
        report = Path(request.working_directory) / ".workspace" / "verification-workloads" / run_id / "junit.xml"
        if self.outcome != "missing":
            report.parent.mkdir(parents=True, exist_ok=True)
            if self.outcome == "malformed":
                report.write_bytes(b"<testsuite><broken></testsuite>")
            else:
                marker = (
                    '<failure message="expected 200, got 500">assertion failed</failure>'
                    if self.outcome == "failed" else ""
                )
                report.write_text(
                    '<testsuite tests="1"><testcase classname="http_runner" '
                    f'name="test_http_case[{run_id}::case-health]" time="0.01">'
                    f'{marker}</testcase></testsuite>',
                    encoding="utf-8",
                )
        now = datetime.now(timezone.utc)
        exit_code = 0 if self.status is ExecutionStatus.SUCCEEDED else (
            1 if self.status is ExecutionStatus.FAILED else None
        )
        return ExecutionResult(
            execution_id=request.execution_id,
            status=self.status,
            started_at=now,
            finished_at=now,
            duration_seconds=0.01,
            exit_code=exit_code,
            stdout="runner finished",
        )


def _approved_case(assets):
    now = datetime.now(timezone.utc)
    case = TestCase(
        case_id="case-health",
        project_id="ruoyi-smoke",
        scenario_id="scenario-health",
        name="RuoYi health endpoint",
        objective="Verify the service health endpoint",
        steps=(TestStep(
            step_id="step-health",
            kind="http_request",
            name="GET health",
            config={"method": "GET", "path": "/health", "headers": {}},
        ),),
        assertions=(TestAssertion(
            assertion_id="assert-health",
            actual="status_code",
            operator="equals",
            expected=200,
        ),),
        status="approved",
        created_at=now,
        updated_at=now,
    )
    assets.save_case(case)


def _run_service(tmp_path, executor):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    artifact_root = tmp_path / "artifacts"
    records = JsonVerificationRepository(tmp_path / "records")
    assets = JsonTestAssetRepository(tmp_path / "assets")
    _approved_case(assets)
    dispatch = VerificationDispatchService(
        executor=executor,
        executor_kind="test-double",
        test_assets=assets,
        verification_records=records,
        workspace_root=workspace,
        artifact_root=artifact_root,
    )
    reconciliation = VerificationResultReconciliationService(
        repository=records,
        artifact_root=artifact_root,
    )
    return VerificationRunService(
        dispatch=dispatch,
        reconciliation=reconciliation,
        repository=records,
        artifact_root=artifact_root,
    ), records


@pytest.mark.parametrize(
    ("outcome", "process_status", "expected_run", "expected_case"),
    [
        ("passed", ExecutionStatus.SUCCEEDED, "completed", "passed"),
        ("failed", ExecutionStatus.FAILED, "failed", "failed"),
        ("missing", ExecutionStatus.SUCCEEDED, "error", "unknown"),
        ("malformed", ExecutionStatus.SUCCEEDED, "error", "unknown"),
        ("passed", ExecutionStatus.TIMED_OUT, "timed_out", "passed"),
        ("passed", ExecutionStatus.CANCELLED, "cancelled", "passed"),
    ],
)
def test_run_service_executes_reconciles_and_retrieves_complete_bundle(
    tmp_path, outcome, process_status, expected_run, expected_case
):
    executor = ReportExecutor(outcome=outcome, status=process_status)
    service, records = _run_service(tmp_path, executor)

    bundle = service.execute(
        run_id="run-e2e",
        project_id="ruoyi-smoke",
        revision="ruoyi-revision-1",
        case_ids=("case-health",),
        policy=HttpWorkloadPolicy(
            base_url="http://ruoyi.test",
            allowed_hosts=("ruoyi.test",),
        ),
    )

    assert bundle.run.status == expected_run
    assert len(bundle.executions) == 1
    assert bundle.executions[0].process_status is process_status
    assert len(bundle.case_results) == 1
    assert bundle.case_results[0].outcome == expected_case
    assert service.get_run("run-e2e") == bundle
    assert records.load_run("run-e2e") == bundle.run

    if outcome in {"passed", "failed", "malformed"}:
        assert len(bundle.reports) == 1
        junit = next(item for item in bundle.artifacts if item.kind == "junit")
        raw = service.read_artifact(junit.artifact_id)
        assert b"<testsuite" in raw
        assert len(raw) == junit.size_bytes
    else:
        assert bundle.reports == ()


class RaisingExecutor:
    def execute(self, request, *, cancel_event=None):
        raise RuntimeError("executor launch failed")


def test_run_service_persists_executor_exception_as_error_without_junit(tmp_path):
    service, records = _run_service(tmp_path, RaisingExecutor())

    bundle = service.execute(
        run_id="run-launch-error",
        project_id="ruoyi-smoke",
        revision="ruoyi-revision-1",
        case_ids=("case-health",),
        policy=HttpWorkloadPolicy(
            base_url="http://ruoyi.test",
            allowed_hosts=("ruoyi.test",),
        ),
    )

    assert bundle.run.status == "error"
    assert bundle.run.diagnostics
    assert len(bundle.executions) == 1
    assert bundle.executions[0].process_status is ExecutionStatus.ERROR
    assert bundle.executions[0].error_type == "RuntimeError"
    assert "executor launch failed" in bundle.executions[0].error_message
    assert len(bundle.case_results) == 1
    assert bundle.case_results[0].outcome == "unknown"
    assert bundle.reports == ()
    assert {item.kind for item in bundle.artifacts} == {"manifest", "stdout", "stderr"}
    assert records.load_run("run-launch-error") == bundle.run


def test_run_service_rejects_artifact_tampering_on_retrieval(tmp_path):
    service, _ = _run_service(tmp_path, ReportExecutor())
    bundle = service.execute(
        run_id="run-artifact",
        project_id="ruoyi-smoke",
        revision="ruoyi-revision-1",
        case_ids=("case-health",),
        policy=HttpWorkloadPolicy(
            base_url="http://ruoyi.test",
            allowed_hosts=("ruoyi.test",),
        ),
    )
    artifact = next(item for item in bundle.artifacts if item.kind == "junit")
    path = tmp_path / "artifacts" / artifact.relative_path
    path.write_bytes(path.read_bytes() + b"tampered")
    with pytest.raises(ValueError, match="size|SHA-256"):
        service.read_artifact(artifact.artifact_id)



def test_run_service_preserves_plan_linkage_through_terminal_reconciliation(tmp_path):
    service, records = _run_service(tmp_path, ReportExecutor())
    bundle = service.execute(
        run_id="run-plan-linked",
        project_id="ruoyi-smoke",
        revision="ruoyi-revision-1",
        case_ids=("case-health",),
        policy=HttpWorkloadPolicy(
            base_url="http://ruoyi.test",
            allowed_hosts=("ruoyi.test",),
        ),
        plan_id="plan-regression-1",
        diff_id="diff-current",
        attempt_number=1,
        triggered_by="release-owner",
    )

    assert bundle.run.status == "completed"
    assert bundle.run.plan_id == "plan-regression-1"
    assert bundle.run.diff_id == "diff-current"
    assert bundle.run.attempt_number == 1
    assert bundle.run.triggered_by == "release-owner"
    assert records.list_plan_runs("ruoyi-smoke", "plan-regression-1") == (bundle.run,)


@pytest.mark.parametrize(
    "linkage",
    [
        {"diff_id": "diff-current"},
        {"plan_id": "plan-regression-1", "attempt_number": 1,
         "triggered_by": "release-owner"},
        {"plan_id": "plan-regression-1", "diff_id": "diff-current",
         "attempt_number": 1},
    ],
)
def test_run_service_rejects_partial_plan_linkage(tmp_path, linkage):
    service, records = _run_service(tmp_path, ReportExecutor())
    with pytest.raises(ValueError, match="must be provided together"):
        service.execute(
            run_id="run-partial-linkage",
            project_id="ruoyi-smoke",
            revision="ruoyi-revision-1",
            case_ids=("case-health",),
            policy=HttpWorkloadPolicy(
                base_url="http://ruoyi.test",
                allowed_hosts=("ruoyi.test",),
            ),
            **linkage,
        )
    assert records.list_runs("ruoyi-smoke") == ()

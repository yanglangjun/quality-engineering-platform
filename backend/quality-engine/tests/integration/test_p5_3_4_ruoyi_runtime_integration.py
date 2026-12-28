"""Opt-in real-RuoYi runtime acceptance through the platform DockerExecutor.

Prerequisites:
- Start the repository's MySQL/Redis and RuoYi fixture.
- Set QE_P534_RUOYI_CONTAINER to the running RuoYi container name or ID.
- Build or provide QE_P534_RUNNER_IMAGE (default qe-verification-runner:local); the image must already be local.
The test never pulls images and uses a per-run internal Docker network.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from datetime import datetime, timezone

import pytest

from api_discovery.execution import DockerExecutionConfig, DockerExecutor, ExecutionStatus
from api_discovery.test_assets.models import TestAssertion, TestCase, TestStep
from api_discovery.test_assets.repository import JsonTestAssetRepository
from api_discovery.verification import (
    HttpWorkloadPolicy,
    JsonVerificationRepository,
    VerificationDispatchService,
    VerificationResultReconciliationService,
    VerificationRunService,
    QualityGateService,
)


def _docker(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ("docker", *args), capture_output=True, text=True, check=False,
    )


def _approved_case(*, case_id: str, expected_status: int) -> TestCase:
    now = datetime.now(timezone.utc)
    return TestCase(
        case_id=case_id,
        project_id="ruoyi-smoke",
        scenario_id="ruoyi-captcha-smoke",
        name=f"RuoYi captcha endpoint returns HTTP {expected_status}",
        objective="Exercise the real RuoYi Spring Boot HTTP endpoint through DockerExecutor",
        steps=(TestStep(
            step_id=f"{case_id}-request",
            kind="http_request",
            name="GET RuoYi captcha endpoint",
            config={"method": "GET", "path": "/captchaImage", "headers": {}},
        ),),
        assertions=(
            TestAssertion(
                assertion_id=f"{case_id}-status",
                actual="status_code",
                operator="equals",
                expected=expected_status,
            ),
            *(
                (TestAssertion(
                    assertion_id=f"{case_id}-payload-code",
                    actual="json:$.code",
                    operator="equals",
                    expected=200,
                ),)
                if expected_status == 200 else ()
            ),
        ),
        status="approved",
        created_at=now,
        updated_at=now,
    )


def test_real_ruoyi_run_persists_pass_and_assertion_failure(tmp_path):
    container_ref = os.environ.get("QE_P534_RUOYI_CONTAINER")
    if not container_ref:
        pytest.skip("set QE_P534_RUOYI_CONTAINER to run the real RuoYi integration probe")
    if not shutil.which("docker"):
        pytest.fail("Docker CLI is required when QE_P534_RUOYI_CONTAINER is configured")

    image = os.environ.get("QE_P534_RUNNER_IMAGE", "qe-verification-runner:local")
    image_check = _docker("image", "inspect", image)
    if image_check.returncode != 0:
        pytest.skip(f"runner image is not available locally; refusing to pull: {image}")

    target_check = _docker(
        "container", "inspect", "--format", "{{.Id}} {{.State.Running}}", container_ref,
    )
    assert target_check.returncode == 0, (
        f"cannot inspect configured RuoYi container {container_ref!r}: "
        f"{target_check.stderr.strip()}"
    )
    target_fields = target_check.stdout.strip().split()
    assert len(target_fields) == 2 and target_fields[1] == "true", (
        f"configured RuoYi container must be running: {target_check.stdout.strip()!r}"
    )
    container_id = target_fields[0].lower()
    assert re.fullmatch(r"[0-9a-f]{64}", container_id), "Docker must return an immutable container ID"

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    artifact_root = tmp_path / "artifacts"
    assets = JsonTestAssetRepository(tmp_path / "assets")
    records = JsonVerificationRepository(tmp_path / "records")
    case_ids = ("ruoyi-captcha-pass", "ruoyi-captcha-fail")
    assets.save_case(_approved_case(case_id=case_ids[0], expected_status=200))
    # This is an intentional negative assertion: the real endpoint returns 200,
    # so the platform must persist a failed testcase rather than infer pass from
    # the process/report wrapper.
    assets.save_case(_approved_case(case_id=case_ids[1], expected_status=418))

    executor = DockerExecutor(DockerExecutionConfig(
        image=image,
        workspace_root=str(workspace),
        cpus=0.5,
        memory="256m",
        pids_limit=64,
    ))
    dispatch = VerificationDispatchService(
        executor=executor,
        executor_kind="docker",
        test_assets=assets,
        verification_records=records,
        workspace_root=workspace,
        artifact_root=artifact_root,
        timeout_seconds=90,
        network_targets={"ruoyi.test": container_id},
    )
    reconciliation = VerificationResultReconciliationService(
        repository=records,
        artifact_root=artifact_root,
    )
    service = VerificationRunService(
        dispatch=dispatch,
        reconciliation=reconciliation,
        repository=records,
        artifact_root=artifact_root,
    )

    bundle = service.execute(
        run_id="ruoyi-runtime-smoke",
        project_id="ruoyi-smoke",
        revision=os.environ.get("QE_P534_RUOYI_REVISION", "local-ruoyi-fixture"),
        case_ids=case_ids,
        policy=HttpWorkloadPolicy(
            base_url="http://ruoyi.test:8080",
            allowed_hosts=("ruoyi.test",),
            request_timeout_seconds=15,
        ),
    )

    assert bundle.run.status == "failed"
    assert len(bundle.executions) == 1
    execution = bundle.executions[0]
    assert execution.process_status is ExecutionStatus.FAILED
    assert len(bundle.case_results) == 2
    outcomes = {item.case_id: item.outcome for item in bundle.case_results}
    assert outcomes == {
        "ruoyi-captcha-pass": "passed",
        "ruoyi-captcha-fail": "failed",
    }
    assert len(bundle.reports) == 1
    assert bundle.reports[0].counts == {"passed": 1, "failed": 1}

    junit = next(item for item in bundle.artifacts if item.kind == "junit")
    assert junit.execution_id == execution.execution_id
    assert junit.artifact_id in execution.artifact_ids
    report_bytes = service.read_artifact(junit.artifact_id)
    assert b"ruoyi-captcha-pass" in report_bytes
    assert b"ruoyi-captcha-fail" in report_bytes
    assert b"<failure" in report_bytes

    # P6.1 consumes the persisted, parser-validated run records. A real
    # assertion failure must fail the gate for this pinned project revision.
    gate_service = QualityGateService(records)
    failed_gate = gate_service.evaluate(bundle.run.run_id)
    assert failed_gate.decision == "failed"
    assert failed_gate.project_id == bundle.run.project_id
    assert failed_gate.revision == bundle.run.revision
    assert failed_gate.counts == {"failed": 1, "passed": 1}
    assert records.load_gate_evaluation(failed_gate.evaluation_id) == failed_gate

    # Exercise a real connection failure through the same RuoYi container
    # attachment and platform-owned runner. The endpoint's port is deliberately
    # unavailable; the runner performs transport I/O in fixture setup, so
    # pytest emits a JUnit <error>. Assertion evaluation remains in call phase
    # and emits <failure>, allowing reconciliation to distinguish the outcomes.
    assets.save_case(_approved_case(
        case_id="ruoyi-captcha-unavailable", expected_status=200,
    ))
    unavailable = service.execute(
        run_id="ruoyi-unavailable-smoke",
        project_id="ruoyi-smoke",
        revision=os.environ.get("QE_P534_RUOYI_REVISION", "local-ruoyi-fixture"),
        case_ids=("ruoyi-captcha-unavailable",),
        policy=HttpWorkloadPolicy(
            base_url="http://ruoyi.test:1",
            allowed_hosts=("ruoyi.test",),
            request_timeout_seconds=3,
        ),
    )
    assert unavailable.run.status == "error"
    assert len(unavailable.executions) == 1
    assert unavailable.executions[0].process_status is ExecutionStatus.FAILED
    assert unavailable.executions[0].exit_code == 1
    assert len(unavailable.case_results) == 1
    assert unavailable.case_results[0].outcome == "error"
    assert len(unavailable.reports) == 1
    assert unavailable.reports[0].counts == {"error": 1}
    error_junit = next(item for item in unavailable.artifacts if item.kind == "junit")
    error_bytes = service.read_artifact(error_junit.artifact_id)
    assert b"ruoyi-captcha-unavailable" in error_bytes
    assert b"<error" in error_bytes

    # Infrastructure errors are inconclusive, never a quality-gate pass.
    error_gate = gate_service.evaluate(unavailable.run.run_id)
    assert error_gate.decision == "inconclusive"
    assert error_gate.counts == {"error": 1}
    assert "run_did_not_complete_normally" in error_gate.reasons
    assert records.load_gate_evaluation(error_gate.evaluation_id) == error_gate

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
import http.client
import json
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import api_discovery.web.server as web_server
from api_discovery.verification.execution_tasks import ExecutionTask, JsonExecutionTaskRepository


PROJECT_ID = "12345678-1234-1234-1234-123456789abc"


class _Registry:
    def __init__(self, database, project_path):
        self.database = Path(database)
        self.project_path = Path(project_path)

    def get(self, project_id):
        assert project_id == PROJECT_ID
        return {"path": str(self.project_path)}


class _TaskRepository:
    event = {
        "schema_version": 1,
        "event_type": "operator_resolution_committed",
        "event_id": "resolution-api",
        "operator": "alice",
        "reason": "Reviewed resource ownership",
    }

    def __init__(self, root):
        self.root = Path(root)

    def list_operator_resolution_events(self, project_id, plan_id):
        return (self.event,)


@dataclass
class _ResolvedTask:
    task_id: str = "task-api"
    status: str = "completed"
    task_version: int = 5
    quarantine_reason: str = "executor state unknown"


def _install_web_fakes(monkeypatch, tmp_path):
    project_path = tmp_path / "project"
    project_path.mkdir()
    registry = _Registry(tmp_path / "projects.sqlite3", project_path)
    monkeypatch.setenv("QE_OPERATOR_TOKEN", "operator-token")
    monkeypatch.setenv("QE_DOCKER_IMAGE", "python:3.12-slim")
    monkeypatch.setenv("QE_EXECUTION_TASK_ROOT", str(tmp_path / "tasks"))
    monkeypatch.setenv("QE_EXECUTION_RESOURCE_ROOT", str(tmp_path / "resource-ledger"))
    monkeypatch.setenv("QE_VERIFICATION_RECORD_ROOT", str(tmp_path / "verification-records"))
    monkeypatch.setenv("QE_VERIFICATION_ROOT", str(tmp_path / "verification"))
    monkeypatch.setattr(web_server, "RiskAnalysisService", lambda *args, **kwargs: object())
    monkeypatch.setattr(web_server, "TestAssetService", lambda *args, **kwargs: object())
    monkeypatch.setattr(web_server, "RegressionSelectionService", lambda *args, **kwargs: object())
    monkeypatch.setattr(
        web_server, "RegressionPlanService",
        lambda *args, **kwargs: SimpleNamespace(
            get=lambda project_id, plan_id: {
                "status": "ready", "selection_fingerprint": "f" * 64,
            }
        ),
    )
    monkeypatch.setattr(web_server, "JsonExecutionTaskRepository", _TaskRepository)
    captured = {}

    class FakeDurableService:
        def __init__(self, **kwargs):
            captured["service_config"] = kwargs

        def revalidate_quarantined_task(self, project_id, plan_id, task_id, **kwargs):
            captured["request"] = {
                "project_id": project_id, "plan_id": plan_id,
                "task_id": task_id, **kwargs,
            }
            if kwargs["token"] != "operator-token":
                raise PermissionError("operator authorization is required")
            return _ResolvedTask()

    monkeypatch.setattr(web_server, "DurableRegressionExecutionService", FakeDurableService)
    handler = web_server.create_handler(
        registry, quality_assets=SimpleNamespace(storage_root=tmp_path / "quality-assets")
    )
    return handler, captured


def _post(handler, body, *, token="operator-token"):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        encoded = json.dumps(body)
        headers = {"Content-Type": "application/json", "Content-Length": str(len(encoded))}
        if token is not None:
            headers["X-QE-Operator-Token"] = token
        connection.request(
            "POST",
            f"/api/projects/{PROJECT_ID}/quality-assets/test-assets/"
            "regression-plans/plan-api/execution-tasks/task-api/resolve",
            body=encoded, headers=headers,
        )
        response = connection.getresponse()
        payload = json.loads(response.read())
        connection.close()
        return response.status, payload
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_operator_resolution_api_uses_header_token_and_returns_audit_event(tmp_path, monkeypatch):
    handler, captured = _install_web_fakes(monkeypatch, tmp_path)
    status, payload = _post(handler, {
        "operator": "alice",
        "reason": "Reviewed resource ownership",
        "operator_resolution_id": "resolution-api",
        "expected_task_version": 4,
    })

    assert status == 200
    assert payload["task"]["status"] == "completed"
    assert payload["audit_event"]["event_id"] == "resolution-api"
    assert captured["request"]["token"] == "operator-token"
    assert captured["request"]["expected_task_version"] == 4
    assert captured["service_config"]["executor_recovery"] is not None
    assert "operator-token" not in json.dumps(payload)


def test_operator_resolution_api_rejects_wrong_token_and_body_token(tmp_path, monkeypatch):
    handler, _ = _install_web_fakes(monkeypatch, tmp_path)
    body = {
        "operator": "alice",
        "reason": "Reviewed resource ownership",
        "operator_resolution_id": "resolution-api",
        "expected_task_version": 4,
    }
    status, payload = _post(handler, body, token="wrong-token")
    assert status == 403
    assert payload["error"]["code"] == "operator_forbidden"

    status, payload = _post(handler, {**body, "token": "operator-token"})
    assert status == 400
    assert payload["error"]["code"] == "invalid_test_asset_request"


def test_operator_resolution_api_refuses_runtime_storage_inside_project(tmp_path, monkeypatch):
    handler, _ = _install_web_fakes(monkeypatch, tmp_path)
    monkeypatch.setenv("QE_EXECUTION_RESOURCE_ROOT", str(tmp_path / "project" / ".runtime"))
    status, payload = _post(handler, {
        "operator": "alice",
        "reason": "Reviewed resource ownership",
        "operator_resolution_id": "resolution-api",
        "expected_task_version": 4,
    })
    assert status == 503
    assert payload["error"]["code"] == "execution_unavailable"


def test_operator_resolution_api_runs_real_durable_service_and_persists_audit(tmp_path, monkeypatch):
    project_path = tmp_path / "project"
    project_path.mkdir()
    registry = _Registry(tmp_path / "projects.sqlite3", project_path)
    task_root = tmp_path / "tasks"
    verification_root = tmp_path / "verification"
    records_root = tmp_path / "verification-records"
    monkeypatch.setenv("QE_OPERATOR_TOKEN", "operator-token")
    monkeypatch.setenv("QE_DOCKER_IMAGE", "python:3.12-slim")
    monkeypatch.setenv("QE_EXECUTION_TASK_ROOT", str(task_root))
    monkeypatch.setenv("QE_EXECUTION_RESOURCE_ROOT", str(tmp_path / "resource-ledger"))
    monkeypatch.setenv("QE_VERIFICATION_RECORD_ROOT", str(records_root))
    monkeypatch.setenv("QE_VERIFICATION_ROOT", str(verification_root))

    class _Records:
        def __init__(self, root):
            self.root = Path(root)

        def load_run(self, run_id):
            assert run_id == "run-api"
            return SimpleNamespace(status="failed")

    class _Adapter:
        def __init__(self):
            self.calls = []

        def verify_absent(self, *, run_id, snapshot):
            self.calls.append((run_id, snapshot["task_id"]))
            return True

    adapter = _Adapter()
    monkeypatch.setattr(web_server, "JsonVerificationRepository", _Records)
    monkeypatch.setattr(
        web_server, "DockerExecutorRecoveryAdapter",
        lambda config, resource_registry: adapter,
    )
    monkeypatch.setattr(web_server, "RiskAnalysisService", lambda *args, **kwargs: object())
    monkeypatch.setattr(web_server, "TestAssetService", lambda *args, **kwargs: object())
    monkeypatch.setattr(web_server, "RegressionSelectionService", lambda *args, **kwargs: object())
    monkeypatch.setattr(
        web_server, "RegressionPlanService",
        lambda *args, **kwargs: SimpleNamespace(
            get=lambda project_id, plan_id: {
                "status": "ready", "selection_fingerprint": "f" * 64,
            }
        ),
    )

    task_repository = JsonExecutionTaskRepository(task_root)
    snapshot = {
        "schema_version": 1, "project_id": PROJECT_ID, "plan_id": "plan-api",
        "task_id": "task-api", "run_id": "run-api", "attempt_number": 1,
        "diff_id": "diff-api", "base_revision": "base", "head_revision": "head",
        "selected_case_ids": ["case-api"],
        "case_fingerprints": {"case-api": {"updated_at": "x", "sha256": "y"}},
        "selection_fingerprint": "f" * 64, "actor": "alice",
    }
    digest = task_repository.save_snapshot(PROJECT_ID, "plan-api", "task-api", snapshot)
    now = datetime.now(timezone.utc).isoformat()
    queued = ExecutionTask(
        task_id="task-api", project_id=PROJECT_ID, plan_id="plan-api",
        run_id="run-api", attempt_number=1, status="queued",
        snapshot_digest=digest, idempotency_key="key-api", operation="start",
        request_fingerprint="b" * 64, actor="alice", created_at=now, updated_at=now,
    )
    task_repository.commit_task(queued)
    claimed = replace(
        queued, status="claimed", worker_id="worker-api",
        lease_epoch=1, task_version=2,
    )
    task_repository.update_task(claimed, expected_version=1)
    running = replace(claimed, status="running", task_version=3)
    task_repository.update_task(running, expected_version=2)
    quarantined = replace(
        running, status="needs_attention", quarantine_reason="executor state unknown",
        diagnostics=("simulated prior process interruption",), task_version=4,
    )
    task_repository.update_task(quarantined, expected_version=3)

    handler = web_server.create_handler(
        registry, quality_assets=SimpleNamespace(storage_root=tmp_path / "quality-assets")
    )
    status, payload = _post(handler, {
        "operator": "alice",
        "reason": "Verified persisted P5 run and executor absence",
        "operator_resolution_id": "resolution-real-service",
        "expected_task_version": 4,
    })

    assert status == 200
    assert payload["task"]["status"] == "completed"
    assert payload["task"]["quarantine_reason"] == "executor state unknown"
    assert payload["audit_event"]["event_id"] == "resolution-real-service"
    assert adapter.calls == [("run-api", "task-api")]
    persisted = task_repository.load_task(PROJECT_ID, "plan-api", "task-api")
    assert persisted.status == "completed"
    assert persisted.operator_resolution_protocol_version == 1
    events = task_repository.list_operator_resolution_events(PROJECT_ID, "plan-api")
    assert len(events) == 1
    assert events[0]["event_id"] == "resolution-real-service"

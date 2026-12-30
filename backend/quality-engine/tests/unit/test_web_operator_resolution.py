from dataclasses import dataclass
from http.server import ThreadingHTTPServer
import http.client
import json
from pathlib import Path
from threading import Thread
from types import SimpleNamespace

import api_discovery.web.server as web_server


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

import json
import subprocess
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

import pytest

from api_discovery.projects import ProjectRegistry
from api_discovery.requirements import RequirementService
from api_discovery.web.server import (
    TaskInboxConfigurationError, TaskRecordCorruptError, collaboration_inbox_path,
    create_handler, read_task_events, read_task_report, read_task_snapshot,
    validate_task_repository_url,
)


def _git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def _write_run_event(root, task_id, run_id, status="completed"):
    events = root / "events"
    events.mkdir(parents=True, exist_ok=True)
    event = {"schema_version": 2, "event_id": uuid4().hex, "task_id": task_id,
             "run_id": run_id, "sequence": 1, "status": status,
             "occurred_at": "2027-01-01T00:00:00Z", "details": {}}
    (events / (task_id + ".jsonl")).write_text(json.dumps(event) + "\\n", encoding="utf-8")
    return event


def test_inbox_requires_explicit_absolute_non_empty_path(tmp_path, monkeypatch):
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", str(tmp_path / "inbox"))
    assert collaboration_inbox_path(type("Registry", (), {"database": tmp_path / "db.sqlite3"})()) == (tmp_path / "inbox")
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", "")
    with pytest.raises(TaskInboxConfigurationError):
        collaboration_inbox_path(type("Registry", (), {"database": tmp_path / "db.sqlite3"})())
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", "relative/inbox")
    with pytest.raises(TaskInboxConfigurationError):
        collaboration_inbox_path(type("Registry", (), {"database": tmp_path / "db.sqlite3"})())


@pytest.mark.parametrize("url", ["https://github.com/../repo", "https://github.com/.hidden/repo",
    "https://user:token@github.com/owner/repo", "https://github.com/owner/repo?token=x", "http://github.com/owner/repo"])
def test_repository_url_rejects_unsafe_or_noncanonical_values(url):
    from api_discovery.projects import ProjectError
    with pytest.raises(ProjectError):
        validate_task_repository_url(url)


def test_event_stream_rejects_non_object_and_contract_mismatch(tmp_path):
    task_id = "a" * 32
    path = tmp_path / "events" / (task_id + ".jsonl")
    path.parent.mkdir()
    path.write_text("[]\n", encoding="utf-8")
    with pytest.raises(TaskRecordCorruptError):
        read_task_events(tmp_path, task_id)
    path.write_text(json.dumps({"schema_version": 1, "event_id": "b" * 32, "task_id": "c" * 32,
        "status": "running", "occurred_at": "2027-01-01T00:00:00Z", "details": {}}) + "\n", encoding="utf-8")
    with pytest.raises(TaskRecordCorruptError):
        read_task_events(tmp_path, task_id)


def test_report_rejects_invalid_verdict(tmp_path):
    task_id = "a" * 32
    run_id = "c" * 32
    path = tmp_path / "reports" / task_id / (run_id + ".json")
    path.parent.mkdir(parents=True)
    _write_run_event(tmp_path, task_id, run_id)
    base = {"task_id": task_id, "run_id": run_id, "execution_status": "completed", "verdict": "PASS",
            "summary": "ok", "findings": [], "evidence": [], "agent": {"model": "test"}}
    path.write_text(json.dumps(base), encoding="utf-8")
    assert read_task_report(tmp_path, task_id) == base
    base["verdict"] = "MAYBE"
    path.write_text(json.dumps(base), encoding="utf-8")
    with pytest.raises(TaskRecordCorruptError):
        read_task_report(tmp_path, task_id)


def test_report_preserves_bounded_diagnostics(tmp_path):
    task_id = "d" * 32
    path = tmp_path / "reports" / (task_id + ".json")
    path.parent.mkdir()
    base = {"task_id": task_id, "run_id": run_id, "execution_status": "failed", "verdict": "INCONCLUSIVE",
            "summary": "Agent response was not valid JSON.", "findings": [], "evidence": [],
            "agent": {"model": "deepseek-flash"},
            "agent_diagnostics": {"schema_version": 1, "stage": "structured_output_validation",
                "status": "invalid", "error_code": "invalid_json", "error_type": "JSONDecodeError",
                "error_message": "Expecting value", "output_sha256": "a" * 64, "output_excerpt": "plain text"},
            "raw_output": "plain text"}
    path.write_text(json.dumps(base), encoding="utf-8")
    assert read_task_report(tmp_path, task_id)["agent_diagnostics"]["error_code"] == "invalid_json"
    assert read_task_report(tmp_path, task_id)["raw_output"] == "plain text"


def test_report_rejects_oversized_raw_output_and_invalid_diagnostic_schema(tmp_path):
    task_id = "e" * 32
    path = tmp_path / "reports" / (task_id + ".json")
    path.parent.mkdir()
    base = {"task_id": task_id, "execution_status": "failed", "verdict": "INCONCLUSIVE",
            "summary": "invalid", "findings": [], "evidence": [], "agent": {"model": "test"},
            "raw_output": "x" * 50001}
    path.write_text(json.dumps(base), encoding="utf-8")
    with pytest.raises(TaskRecordCorruptError):
        read_task_report(tmp_path, task_id)
    base["raw_output"] = "x"
    base["agent_diagnostics"] = {"schema_version": 99, "stage": "bad", "status": "invalid"}
    path.write_text(json.dumps(base), encoding="utf-8")
    with pytest.raises(TaskRecordCorruptError):
        read_task_report(tmp_path, task_id)


@pytest.fixture
def app(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _git(workspace, "init", "-b", "main")
    _git(workspace, "config", "user.name", "QE Test")
    _git(workspace, "config", "user.email", "qe@example.test")
    (workspace / "api.py").write_text("value = 1\n", encoding="utf-8")
    _git(workspace, "add", "api.py")
    _git(workspace, "commit", "-m", "base")
    base_sha = _git(workspace, "rev-parse", "HEAD")
    (workspace / "api.py").write_text("value = 2\n", encoding="utf-8")
    _git(workspace, "commit", "-am", "change")
    target_sha = _git(workspace, "rev-parse", "HEAD")
    _git(workspace, "remote", "add", "origin", "https://github.com/example/demo")
    registry = ProjectRegistry(tmp_path / "state" / "registry.sqlite3", [tmp_path])
    project = registry.register(name="Demo", path=str(workspace))
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(registry))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield "http://127.0.0.1:{}".format(server.server_port), registry, project, base_sha, target_sha
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _request(url, payload):
    request = Request(url, data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json"}, method="POST")
    return urlopen(request)


def test_confirmed_requirement_and_diff_create_immutable_verification_task(app, tmp_path, monkeypatch):
    base, registry, project, base_sha, target_sha = app
    inbox = tmp_path / "shared" / "inbox"
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", str(inbox))
    with _request(base + "/api/projects/" + project["id"] + "/requirements", {
        "title": "API value", "description": "Returns the configured value.",
        "acceptance_criteria": ["GET /value returns 2"],
    }) as response:
        requirement = json.loads(response.read())["requirement"]
    assert requirement["status"] == "draft"
    with _request(base + "/api/projects/" + project["id"] + "/requirements/" +
                  requirement["requirement_id"] + "/versions/1/confirm", {}) as response:
        confirmed = json.loads(response.read())["requirement"]
    assert confirmed["status"] == "confirmed"
    with _request(base + "/api/projects/" + project["id"] + "/verification-tasks", {
        "requirement_id": requirement["requirement_id"], "requirement_version": 1,
        "base_commit_sha": base_sha, "target_commit_sha": target_sha,
    }) as response:
        created = json.loads(response.read())["task"]
    task_id = created["task_id"]
    stored = json.loads((inbox / (task_id + ".json")).read_text(encoding="utf-8"))
    assert stored["schema_version"] == 2
    assert stored["base_commit_sha"] == base_sha
    assert stored["target_commit_sha"] == target_sha
    assert stored["requirement_snapshot"]["content_sha256"] == confirmed["content_sha256"]
    assert stored["code_change"]["diff_sha256"]
    assert "acceptance_prompt" not in stored
    assert "branch" not in stored
    assert stored["task_sha256"] == created["task_sha256"]
    record_path = tmp_path / "state" / "verification-records" / "verification-tasks" / (task_id + ".json")
    assert json.loads(record_path.read_text(encoding="utf-8"))["record"]["task_sha256"] == stored["task_sha256"]
    with urlopen(base + "/api/verification-tasks/" + task_id) as response:
        assert json.loads(response.read())["status"] == "queued"
    run_id = uuid4().hex
    event = {"schema_version": 2, "event_id": uuid4().hex, "task_id": task_id,
             "run_id": run_id, "sequence": 1, "status": "completed",
             "occurred_at": "2027-01-01T00:00:00Z",
             "details": {"execution_status": "completed", "test_verdict": "PASS"}}
    (inbox / "events").mkdir()
    (inbox / "events" / (task_id + ".jsonl")).write_text(json.dumps(event) + "\n", encoding="utf-8")
    report = {"task_id": task_id, "run_id": run_id, "project_id": project["id"], "repository_url": stored["repository_url"],
        "base_commit_sha": base_sha, "target_commit_sha": target_sha, "task_sha256": stored["task_sha256"],
        "requirement_snapshot_sha256": stored["requirement_snapshot"]["content_sha256"],
        "diff_sha256": stored["code_change"]["diff_sha256"], "execution_status": "completed",
        "test_verdict": "PASS", "verdict": "PASS", "summary": "verified", "findings": [],
        "evidence": [], "agent": {"model": "test"}}
    report_dir = inbox / "reports" / task_id
    report_dir.mkdir(parents=True)
    (report_dir / (run_id + ".json")).write_text(json.dumps(report), encoding="utf-8")
    with urlopen(base + "/api/verification-tasks/" + task_id) as response:
        state = json.loads(response.read())
    assert state["status"] == "completed"
    assert state["report"]["verdict"] == "PASS"
    assert state["verification_id"] == task_id


def test_unconfirmed_requirement_cannot_create_task(app, monkeypatch, tmp_path):
    base, registry, project, base_sha, target_sha = app
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", str(tmp_path / "inbox"))
    service = RequirementService(registry.engine)
    requirement = service.create(project["id"], title="Draft", acceptance_criteria=["Must be confirmed"])
    with pytest.raises(HTTPError) as error:
        _request(base + "/api/projects/" + project["id"] + "/verification-tasks", {
            "requirement_id": requirement["requirement_id"], "requirement_version": 1,
            "base_commit_sha": base_sha, "target_commit_sha": target_sha,
        })
    assert error.value.code == 409

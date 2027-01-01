import json
import subprocess
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

import pytest

from qep.projects import ProjectRegistry
from qep.web.server import (
    TaskInboxConfigurationError, TaskRecordCorruptError, collaboration_inbox_path,
    create_handler, read_task_events, read_task_report, read_task_snapshot,
    validate_task_repository_url,
)


def _git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def _post(url, payload):
    request = Request(url, data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json"}, method="POST")
    return urlopen(request)


@pytest.fixture
def app(tmp_path, postgres_engine):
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
    registry = ProjectRegistry(tmp_path / "state" / "registry", [tmp_path], engine=postgres_engine)
    project = registry.register(name="Demo", path=str(workspace))
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(registry))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield "http://127.0.0.1:{}".format(server.server_port), project, base_sha, target_sha
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_inbox_requires_explicit_absolute_path(tmp_path, monkeypatch):
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", str(tmp_path / "inbox"))
    assert collaboration_inbox_path(object()) == tmp_path / "inbox"
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", "relative/inbox")
    with pytest.raises(TaskInboxConfigurationError):
        collaboration_inbox_path(object())


@pytest.mark.parametrize("url", [
    "https://github.com/../repo", "https://github.com/.hidden/repo",
    "https://user:token@github.com/owner/repo", "https://github.com/owner/repo?token=x",
    "http://github.com/owner/repo",
])
def test_repository_url_rejects_unsafe_values(url):
    from qep.projects import ProjectError
    with pytest.raises(ProjectError):
        validate_task_repository_url(url)


def test_confirmed_requirement_and_exact_diff_create_and_complete_task(app, tmp_path, monkeypatch):
    base, project, base_sha, target_sha = app
    inbox = tmp_path / "shared" / "inbox"
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", str(inbox))
    with _post(base + "/api/projects/" + project["id"] + "/requirements", {
        "title": "API value", "description": "Returns the configured value.",
        "acceptance_criteria": ["GET /value returns 2"],
    }) as response:
        requirement = json.loads(response.read())["requirement"]
    assert requirement["status"] == "draft"
    with _post(base + "/api/projects/" + project["id"] + "/requirements/" +
               requirement["requirement_id"] + "/versions/1/confirm", {}) as response:
        confirmed = json.loads(response.read())["requirement"]
    assert confirmed["status"] == "confirmed"
    with _post(base + "/api/projects/" + project["id"] + "/verification-tasks", {
        "requirement_id": requirement["requirement_id"], "requirement_version": 1,
        "base_commit_sha": base_sha, "target_commit_sha": target_sha,
    }) as response:
        created = json.loads(response.read())["task"]
    task_id = created["task_id"]
    stored = json.loads((inbox / (task_id + ".json")).read_text(encoding="utf-8"))
    assert stored["schema_version"] == 2
    completed_snapshot_dir = inbox / "completed"
    completed_snapshot_dir.mkdir(exist_ok=True)
    (completed_snapshot_dir / (task_id + ".json")).write_text(
        (inbox / (task_id + ".json")).read_text(encoding="utf-8"), encoding="utf-8")
    assert read_task_snapshot(inbox, task_id) == stored
    assert stored["base_commit_sha"] == base_sha
    assert stored["target_commit_sha"] == target_sha
    assert stored["requirement_snapshot"]["content_sha256"] == confirmed["content_sha256"]
    assert stored["code_change"]["diff_sha256"]
    assert set(stored) == {"schema_version", "task_id", "project_id", "created_at", "repository_url",\n                         "base_commit_sha", "target_commit_sha", "requirement_snapshot", "code_change",\n                         "task_sha256", "status"}
    assert stored["task_sha256"] == created["task_sha256"]
    assert created["dispatched_at"] is not None

    run_id = uuid4().hex
    statuses = ["claimed", "prepared", "running", "completed"]
    events = []
    for sequence, status in enumerate(statuses, start=1):
        details = {}
        if status == "completed":
            details = {"execution_status": "completed", "test_verdict": "PASS"}
        events.append({"schema_version": 2, "event_id": uuid4().hex, "task_id": task_id,
            "run_id": run_id, "sequence": sequence, "status": status,
            "occurred_at": "2027-01-01T00:00:0{}Z".format(sequence), "details": details})
    (inbox / "events").mkdir()
    (inbox / "events" / (task_id + ".jsonl")).write_text(
        "".join(json.dumps(item) + "\n" for item in events), encoding="utf-8")
    report = {"task_id": task_id, "run_id": run_id, "project_id": project["id"],
        "repository_url": stored["repository_url"], "base_commit_sha": base_sha,
        "target_commit_sha": target_sha, "task_sha256": stored["task_sha256"],
        "requirement_snapshot_sha256": stored["requirement_snapshot"]["content_sha256"],
        "diff_sha256": stored["code_change"]["diff_sha256"], "execution_status": "completed",
        "verdict": "PASS", "test_verdict": "PASS", "summary": "verified",
        "findings": [], "evidence": [{"file": "pytest", "detail": "3 tests passed"}],
        "agent": {"model": "test"}}
    report_dir = inbox / "reports" / task_id
    report_dir.mkdir(parents=True)
    (report_dir / (run_id + ".json")).write_text(json.dumps(report), encoding="utf-8")

    assert read_task_snapshot(inbox, task_id)["task_sha256"] == stored["task_sha256"]
    assert len(read_task_events(inbox, task_id)) == 4
    assert read_task_report(inbox, task_id)["run_id"] == run_id
    with urlopen(base + "/api/verification-tasks/" + task_id) as response:
        state = json.loads(response.read())["task"]
    assert state["status"] == "completed"
    assert state["verdict"] == "PASS"
    assert len(state["runs"]) == 1 and state["runs"][0]["run_id"] == run_id
    assert state["human_decision"] == "pending"

    with _post(base + "/api/projects/" + project["id"] + "/verification-tasks/" +
               task_id + "/decisions", {"decision": "accepted", "note": ""}) as response:
        accepted = json.loads(response.read())["task"]
    assert accepted["human_decision"] == "accepted"
    assert accepted["human_decisions"][0]["actor"] == "local-user"


def test_unconfirmed_requirement_cannot_create_task(app, tmp_path, monkeypatch):
    base, project, base_sha, target_sha = app
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", str(tmp_path / "inbox"))
    with _post(base + "/api/projects/" + project["id"] + "/requirements", {
        "title": "Draft", "acceptance_criteria": ["Must be confirmed"],
    }) as response:
        requirement = json.loads(response.read())["requirement"]
    with pytest.raises(HTTPError) as error:
        _post(base + "/api/projects/" + project["id"] + "/verification-tasks", {
            "requirement_id": requirement["requirement_id"], "requirement_version": 1,
            "base_commit_sha": base_sha, "target_commit_sha": target_sha,
        })
    assert error.value.code == 409


def test_event_stream_rejects_duplicate_sequence(tmp_path):
    inbox = tmp_path
    task_id = "a" * 32
    run_id = "b" * 32
    events = inbox / "events"
    events.mkdir()
    item = {"schema_version": 2, "event_id": "c" * 32, "task_id": task_id,
            "run_id": run_id, "sequence": 1, "status": "claimed",
            "occurred_at": "2027-01-01T00:00:00Z", "details": {}}
    (events / (task_id + ".jsonl")).write_text(json.dumps(item) + "\n" + json.dumps(item), encoding="utf-8")
    with pytest.raises(TaskRecordCorruptError):
        read_task_events(inbox, task_id)

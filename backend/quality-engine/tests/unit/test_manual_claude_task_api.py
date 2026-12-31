import json
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

import pytest

from api_discovery.projects import ProjectRegistry
from api_discovery.web.server import (
    TaskInboxConfigurationError,
    TaskRecordCorruptError,
    collaboration_inbox_path,
    create_handler,
    read_task_events,
    read_task_report,
    validate_task_branch,
    validate_task_repository_url,
)


def test_inbox_requires_explicit_absolute_non_empty_path(tmp_path, monkeypatch):
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", str(tmp_path / "inbox"))
    assert collaboration_inbox_path(type("Registry", (), {"database": tmp_path / "db.sqlite3"})()) == (tmp_path / "inbox")
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", "")
    with pytest.raises(TaskInboxConfigurationError):
        collaboration_inbox_path(type("Registry", (), {"database": tmp_path / "db.sqlite3"})())
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", "relative/inbox")
    with pytest.raises(TaskInboxConfigurationError):
        collaboration_inbox_path(type("Registry", (), {"database": tmp_path / "db.sqlite3"})())


@pytest.mark.parametrize("url", [
    "https://github.com/../repo",
    "https://github.com/.hidden/repo",
    "https://user:token@github.com/owner/repo",
    "https://github.com/owner/repo?token=x",
    "http://github.com/owner/repo",
])
def test_repository_url_rejects_unsafe_or_noncanonical_values(url):
    from api_discovery.projects import ProjectError
    with pytest.raises(ProjectError):
        validate_task_repository_url(url)


@pytest.mark.parametrize("branch", [
    "../main", "feature/..", "feature//main", "feature/.hidden",
    "feature/name.lock", "feature/name.", "feature name", "a\\b", "-option",
])
def test_branch_rejects_invalid_git_ref_components(branch):
    from api_discovery.projects import ProjectError
    with pytest.raises(ProjectError):
        validate_task_branch(branch)


def test_event_stream_rejects_non_object_and_contract_mismatch(tmp_path):
    task_id = "a" * 32
    path = tmp_path / "events" / (task_id + ".jsonl")
    path.parent.mkdir()
    path.write_text("[]\n", encoding="utf-8")
    with pytest.raises(TaskRecordCorruptError):
        read_task_events(tmp_path, task_id)
    path.write_text(json.dumps({
        "schema_version": 1, "event_id": "b" * 32, "task_id": "c" * 32,
        "status": "running", "occurred_at": "2026-12-31T00:00:00Z", "details": {},
    }) + "\n", encoding="utf-8")
    with pytest.raises(TaskRecordCorruptError):
        read_task_events(tmp_path, task_id)


def test_report_rejects_wrong_identity_and_invalid_verdict(tmp_path):
    task_id = "a" * 32
    path = tmp_path / "reports" / (task_id + ".json")
    path.parent.mkdir()
    base = {"task_id": task_id, "execution_status": "completed", "verdict": "PASS",
            "summary": "ok", "findings": [], "evidence": [], "agent": {"model": "test"}}
    path.write_text(json.dumps(base), encoding="utf-8")
    assert read_task_report(tmp_path, task_id) == base
    base["verdict"] = "MAYBE"
    path.write_text(json.dumps(base), encoding="utf-8")
    with pytest.raises(TaskRecordCorruptError):
        read_task_report(tmp_path, task_id)


def test_report_preserves_bounded_agent_diagnostics_and_raw_output(tmp_path):
    task_id = "d" * 32
    path = tmp_path / "reports" / (task_id + ".json")
    path.parent.mkdir()
    base = {"task_id": task_id, "execution_status": "failed", "verdict": "INSUFFICIENT_EVIDENCE",
            "summary": "Agent response was not valid JSON.", "findings": [], "evidence": [],
            "agent": {"model": "deepseek-v4-flash"},
            "agent_diagnostics": {"schema_version": 1, "stage": "structured_output_validation",
                                  "status": "invalid", "error_code": "invalid_json",
                                  "error_type": "JSONDecodeError", "error_message": "Expecting value",
                                  "output_sha256": "a" * 64, "output_excerpt": "plain text"},
            "raw_output": "plain text"}
    path.write_text(json.dumps(base), encoding="utf-8")
    assert read_task_report(tmp_path, task_id)["agent_diagnostics"]["error_code"] == "invalid_json"
    assert read_task_report(tmp_path, task_id)["raw_output"] == "plain text"


def test_report_rejects_oversized_raw_output_and_invalid_diagnostic_schema(tmp_path):
    task_id = "e" * 32
    path = tmp_path / "reports" / (task_id + ".json")
    path.parent.mkdir()
    base = {"task_id": task_id, "execution_status": "failed", "verdict": "INSUFFICIENT_EVIDENCE",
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
def http_server(tmp_path):
    registry = ProjectRegistry(tmp_path / "state" / "projects.sqlite3", [tmp_path])
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(registry))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield "http://127.0.0.1:{}".format(server.server_port)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def post_task(base, *, headers=None, body=None):
    payload = body if body is not None else {
        "repository_url": "https://github.com/example/demo",
        "branch": "main",
        "target_commit_sha": "a" * 40,
        "acceptance_prompt": "Verify the exact commit.",
    }
    encoded = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
    request = Request(base + "/api/claude-test-tasks", data=encoded,
                      headers=headers or {"Content-Type": "application/json"}, method="POST")
    return urlopen(request)


def test_http_task_submission_and_status_readback(http_server, tmp_path, monkeypatch):
    inbox = tmp_path / "shared" / "inbox"
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", str(inbox))
    with post_task(http_server) as response:
        assert response.status == 201
        created = json.loads(response.read())["task"]
    task_id = created["task_id"]
    stored = json.loads((inbox / (task_id + ".json")).read_text(encoding="utf-8"))
    assert stored["target_commit_sha"] == "a" * 40
    assert stored["prompt_sha256"] == created["prompt_sha256"]
    record_path = tmp_path / "state" / "verification-records" / "independent-verifications" / (task_id + ".json")
    record_payload = json.loads(record_path.read_text(encoding="utf-8"))
    assert record_payload["record"]["task_id"] == task_id
    assert record_payload["record"]["project_id"] is None
    assert not list(inbox.glob("*.tmp"))
    with urlopen(http_server + "/api/claude-test-tasks/" + task_id) as response:
        state = json.loads(response.read())
    assert state["status"] == "queued"
    event = {"schema_version": 1, "event_id": uuid4().hex, "task_id": task_id,
             "status": "completed", "occurred_at": datetime.now(timezone.utc).isoformat(),
             "details": {"execution_status": "completed", "test_verdict": "PASS_WITH_WARNINGS"}}
    (inbox / "events").mkdir()
    (inbox / "events" / (task_id + ".jsonl")).write_text(json.dumps(event) + "\n", encoding="utf-8")
    report = {"task_id": task_id, "repository_url": stored["repository_url"], "branch": "main",
              "target_commit_sha": "a" * 40, "prompt_sha256": stored["prompt_sha256"],
              "execution_status": "completed", "verdict": "PASS_WITH_WARNINGS",
              "summary": "reviewed", "findings": [], "evidence": [], "agent": {"model": "test"}}
    (inbox / "reports").mkdir()
    (inbox / "reports" / (task_id + ".json")).write_text(json.dumps(report), encoding="utf-8")
    with urlopen(http_server + "/api/claude-test-tasks/" + task_id) as response:
        state = json.loads(response.read())
    assert state["status"] == "completed"
    assert state["report"]["verdict"] == "PASS_WITH_WARNINGS"
    assert state["verification_id"] == task_id
    updated_record = json.loads(record_path.read_text(encoding="utf-8"))["record"]
    assert updated_record["task_status"] == "completed"
    assert updated_record["verdict"] == "PASS_WITH_WARNINGS"
    assert updated_record["task_events"][0]["event_id"] == event["event_id"]


def test_http_task_submission_rejects_bad_content_type_and_relative_inbox(http_server, tmp_path, monkeypatch):
    with pytest.raises(HTTPError) as error:
        post_task(http_server, headers={"Content-Type": "text/plain"})
    assert error.value.code == 400
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", "relative/inbox")
    with pytest.raises(HTTPError) as error:
        post_task(http_server)
    assert error.value.code == 503


def test_http_task_submission_rejects_oversized_body(http_server):
    payload = b" " * 350001
    with pytest.raises(HTTPError) as error:
        post_task(http_server, body=payload)
    assert error.value.code == 413


def test_http_task_status_reports_corrupt_event_as_controlled_error(http_server, tmp_path, monkeypatch):
    inbox = tmp_path / "inbox"
    monkeypatch.setenv("QE_COLLABORATION_TASK_INBOX", str(inbox))
    task_id = "d" * 32
    inbox.mkdir()
    (inbox / (task_id + ".json")).write_text("{}", encoding="utf-8")
    (inbox / "events").mkdir()
    (inbox / "events" / (task_id + ".jsonl")).write_text("[]\n", encoding="utf-8")
    with pytest.raises(HTTPError) as error:
        urlopen(http_server + "/api/claude-test-tasks/" + task_id)
    assert error.value.code == 500
    assert json.loads(error.value.read())["error"]["code"] == "task_record_corrupt"

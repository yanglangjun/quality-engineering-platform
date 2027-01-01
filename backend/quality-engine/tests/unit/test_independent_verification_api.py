import json
from datetime import datetime, timezone
from hashlib import sha256
import subprocess
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import Request, urlopen

from api_discovery.projects import ProjectRegistry
from api_discovery.verification import JsonIndependentVerificationRepository
from api_discovery.web.server import create_handler


def _git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def _task(project_id):
    now = datetime.now(timezone.utc).isoformat()
    requirement = {"requirement_id": "REQ-1", "version": "1", "title": "API",
                   "description": "Confirmed behavior", "acceptance_criteria": ["Returns data"]}
    requirement["content_sha256"] = sha256(json.dumps(requirement, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()
    diff = "diff --git a/api.py b/api.py\n-old\n+new"
    code_change = {"diff_format": "git-unified-diff", "diff": diff,
                   "diff_sha256": sha256(diff.encode()).hexdigest(),
                   "changed_files": [{"path": "api.py", "status": "modified", "additions": 1, "deletions": 1}]}
    value = {"schema_version": 2, "task_id": "a" * 32, "project_id": project_id,
             "created_at": now, "repository_url": "https://github.com/example/demo",
             "base_commit_sha": "b" * 40, "target_commit_sha": "c" * 40,
             "requirement_snapshot": requirement, "code_change": code_change, "status": "queued"}
    value["task_sha256"] = sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()
    return value


def test_project_scoped_verification_task_history_and_human_decision(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _git(workspace, "init", "-b", "main")
    _git(workspace, "config", "user.name", "QE Test")
    _git(workspace, "config", "user.email", "qe@example.test")
    (workspace / "README.md").write_text("# project\n", encoding="utf-8")
    _git(workspace, "add", "README.md")
    _git(workspace, "commit", "-m", "initial")
    registry = ProjectRegistry(tmp_path / "state" / "registry.sqlite3", [tmp_path])
    project = registry.register(name="Demo", path=str(workspace))
    task = _task(project["id"])
    records = JsonIndependentVerificationRepository(tmp_path / "state" / "verification-records")
    event = {"schema_version": 1, "event_id": "d" * 32, "task_id": task["task_id"],
             "status": "completed", "occurred_at": task["created_at"],
             "details": {"execution_status": "completed", "test_verdict": "PASS"}}
    report = {"task_id": task["task_id"], "project_id": project["id"],
              "repository_url": task["repository_url"], "base_commit_sha": task["base_commit_sha"],
              "target_commit_sha": task["target_commit_sha"], "task_sha256": task["task_sha256"],
              "requirement_snapshot_sha256": task["requirement_snapshot"]["content_sha256"],
              "diff_sha256": task["code_change"]["diff_sha256"], "execution_status": "completed",
              "verdict": "PASS", "test_verdict": "PASS", "summary": "Reviewed.",
              "findings": [], "evidence": [], "agent": {"model": "test-model"}}
    records.sync_task(task, [event], report)
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(registry))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:{}".format(server.server_port)
    try:
        with urlopen(base + "/api/projects/" + project["id"] + "/verification-tasks?verdict=PASS") as response:
            data = json.loads(response.read())
        assert len(data["tasks"]) == 1
        item = data["tasks"][0]
        assert item["task_id"] == task["task_id"]
        assert item["verdict"] == "PASS"
        assert item["human_decision"] == "pending"
        with urlopen(base + "/api/projects/" + project["id"] + "/verification-tasks/" + task["task_id"]) as response:
            detail = json.loads(response.read())["task"]
        assert detail["report"]["summary"] == "Reviewed."
        payload = json.dumps({"decision": "accepted", "note": ""}).encode()
        request = Request(base + "/api/projects/" + project["id"] + "/verification-tasks/" +
                          task["task_id"] + "/decisions", data=payload,
                          headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(request) as response:
            accepted = json.loads(response.read())["task"]
        assert accepted["human_decision"] == "accepted"
        assert accepted["human_decisions"][0]["actor"] == "local-user"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

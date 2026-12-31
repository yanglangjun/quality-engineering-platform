import json
from sqlalchemy import update

from api_discovery.persistence.metadata import projects
import subprocess
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from api_discovery.projects import ProjectRegistry
from api_discovery.verification import JsonIndependentVerificationRepository
from api_discovery.web.server import create_handler


def _git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def test_project_scoped_independent_verification_history_and_human_decision(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _git(workspace, "init", "-b", "main")
    _git(workspace, "config", "user.name", "QE Test")
    _git(workspace, "config", "user.email", "qe@example.test")
    (workspace / "README.md").write_text("# project\\n", encoding="utf-8")
    _git(workspace, "add", "README.md")
    _git(workspace, "commit", "-m", "initial")
    registry = ProjectRegistry(tmp_path / "state" / "projects.sqlite3", [tmp_path])
    project = registry.register(name="Demo", path=str(workspace))
    with registry.engine.begin() as connection:
        connection.execute(update(projects).where(projects.c.project_id == project["id"]).values(
            repository_url="https://github.com/example/demo"
        ))
    records = JsonIndependentVerificationRepository(tmp_path / "state" / "verification-records")
    task_id = "a" * 32
    prompt = "Review the target commit."
    from datetime import datetime, timezone
    from hashlib import sha256
    created_at = datetime.now(timezone.utc).isoformat()
    task = {"task_id": task_id, "created_at": created_at,
            "repository_url": "https://github.com/example/demo", "branch": "main",
            "target_commit_sha": "b" * 40, "acceptance_prompt": prompt,
            "prompt_sha256": sha256(prompt.encode()).hexdigest()}
    event = {"schema_version": 1, "event_id": "c" * 32, "task_id": task_id,
             "status": "completed", "occurred_at": created_at,
             "details": {"execution_status": "completed", "test_verdict": "PASS_WITH_WARNINGS"}}
    report = {"task_id": task_id, "execution_status": "completed",
              "verdict": "PASS_WITH_WARNINGS", "summary": "Reviewed.",
              "findings": [], "evidence": [], "agent": {"model": "test-model"}}
    records.sync_task(task, [], None, project_id=project["id"])
    records.sync_task(task, [event], report, project_id=project["id"])
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(registry))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:{}".format(server.server_port)
    try:
        with urlopen(base + "/api/projects/" + project["id"] + "/independent-verifications?verdict=PASS_WITH_WARNINGS") as response:
            data = json.loads(response.read())
        assert len(data["verifications"]) == 1
        item = data["verifications"][0]
        assert item["task_id"] == task_id
        assert item["verdict"] == "PASS_WITH_WARNINGS"
        assert item["human_decision"] == "pending"
        with urlopen(base + "/api/projects/" + project["id"] + "/independent-verifications/" + task_id) as response:
            detail = json.loads(response.read())["verification"]
        assert detail["report"]["summary"] == "Reviewed."
        payload = json.dumps({"decision": "accepted", "note": ""}).encode()
        request = Request(base + "/api/projects/" + project["id"] + "/independent-verifications/" + task_id + "/decisions",
                          data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(request) as response:
            accepted = json.loads(response.read())["verification"]
        assert accepted["human_decision"] == "accepted"
        assert accepted["human_decisions"][0]["actor"] == "local-user"
        with urlopen(base + "/api/projects/" + project["id"] + "/independent-verifications?decision=accepted") as response:
            filtered = json.loads(response.read())["verifications"]
        assert len(filtered) == 1
        bad_payload = json.dumps({"decision": "rejected", "note": ""}).encode()
        bad_request = Request(base + "/api/projects/" + project["id"] + "/independent-verifications/" + task_id + "/decisions",
                              data=bad_payload, headers={"Content-Type": "application/json"}, method="POST")
        try:
            urlopen(bad_request)
            raise AssertionError("rejection without a note should fail")
        except HTTPError as error:
            assert error.code == 400
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

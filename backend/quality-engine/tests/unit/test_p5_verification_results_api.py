import hashlib
import json
import os
from sqlalchemy import update

from api_discovery.persistence.metadata import projects
import subprocess
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import urlopen

from api_discovery.projects import ProjectRegistry
from api_discovery.verification import (
    ArtifactRecord, JsonVerificationRepository, TestCaseResult, TestReport, VerificationRun,
)
from api_discovery.web.server import create_handler


def _git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def test_p5_verification_runs_results_and_artifact_download_are_project_scoped(tmp_path, monkeypatch):
    state = tmp_path / "state"
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _git(workspace, "init", "-b", "main")
    _git(workspace, "config", "user.name", "QE Test")
    _git(workspace, "config", "user.email", "qe@example.test")
    (workspace / "README.md").write_text("# Demo\n", encoding="utf-8")
    _git(workspace, "add", "README.md")
    _git(workspace, "commit", "-m", "initial")
    registry = ProjectRegistry(state / "projects.sqlite3", [tmp_path])
    project = registry.register(name="P5 Demo", path=str(workspace))
    with registry.engine.begin() as connection:
        connection.execute(update(projects).where(projects.c.project_id == project["id"]).values(
            repository_url="https://github.com/example/p5-demo"
        ))

    records_root = state / "verification-records"
    artifact_root = state / "verification" / "artifacts"
    monkeypatch.setenv("QE_VERIFICATION_RECORD_ROOT", str(records_root))
    monkeypatch.setenv("QE_VERIFICATION_ROOT", str(state / "verification"))
    repository = JsonVerificationRepository(records_root)
    run_id, case_id, artifact_id, report_id, result_id = ("a" * 32, "b" * 32, "c" * 32, "d" * 32, "e" * 32)
    revision = "f" * 40
    payload = b"<testsuite tests='1' failures='0'/>"
    relative_path = "runs/" + run_id + "/junit.xml"
    artifact_path = artifact_root / relative_path
    artifact_path.parent.mkdir(parents=True)
    artifact_path.write_bytes(payload)
    artifact = ArtifactRecord(
        artifact_id=artifact_id, run_id=run_id, kind="junit",
        relative_path=relative_path, media_type="application/xml",
        size_bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest(),
    )
    run = VerificationRun(run_id=run_id, project_id=project["id"], revision=revision,
                          case_ids=(case_id,), status="queued")
    result = TestCaseResult(result_id=result_id, run_id=run_id, case_id=case_id, outcome="passed")
    report = TestReport(report_id=report_id, run_id=run_id, source_artifact_id=artifact_id,
                        parser_version="test-parser", counts={"passed": 1})
    repository.save_run(run)
    repository.save_case_result(result)
    repository.save_artifact(artifact)
    repository.save_report(report)

    server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(registry))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:{}".format(server.server_port)
    try:
        with urlopen(base + "/api/projects/" + project["id"] + "/verification-runs") as response:
            listing = json.loads(response.read())["verifications"]
        assert len(listing) == 1
        assert listing[0]["case_result_counts"] == {"passed": 1}
        with urlopen(base + "/api/projects/" + project["id"] + "/verification-runs/" + run_id) as response:
            detail = json.loads(response.read())["verification"]
        assert detail["run"]["revision"] == revision
        assert detail["case_results"][0]["outcome"] == "passed"
        assert detail["reports"][0]["parser_version"] == "test-parser"
        with urlopen(base + "/api/projects/" + project["id"] + "/verification-runs/" + run_id + "/artifacts/" + artifact_id) as response:
            assert response.headers["Content-Type"] == "application/xml"
            assert response.read() == payload
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

import json
from http.server import ThreadingHTTPServer
from pathlib import Path
import subprocess
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import pytest
from api_discovery.projects import ProjectError, ProjectNotFoundError, ProjectRegistry
from api_discovery.web.server import create_handler

def git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True).stdout.strip()

@pytest.fixture
def repo(tmp_path):
    root=tmp_path/"repos"; project=root/"demo"; project.mkdir(parents=True)
    git(project,"init","-b","main"); git(project,"config","user.name","QE Test"); git(project,"config","user.email","qe@example.test")
    (project/"README.md").write_text("# Demo\n"); git(project,"add","README.md"); git(project,"commit","-m","initial project")
    (project/"app.py").write_text("pass\n"); git(project,"add","app.py"); git(project,"commit","-m","add app")
    (project/"nested").mkdir()
    return root,project

def test_registration_persistence_git_status_and_revisions(tmp_path,repo):
    root,project=repo; db=tmp_path/"state"/"projects.sqlite3"; registry=ProjectRegistry(db,[root])
    item=registry.register(name="Demo",path=str(project),language="Python")
    assert registry.connection(item["id"])["branch"]=="main"
    assert registry.connection(item["id"])["dirty"] is False
    revisions=registry.revisions(item["id"])
    assert [r["message"] for r in revisions]==["add app","initial project"]
    assert len(revisions[0]["sha"])==40
    assert ProjectRegistry(db,[root]).get(item["id"])["name"]=="Demo"

def test_rejects_outside_non_git_subdirectory_and_duplicate(tmp_path,repo):
    root,project=repo; registry=ProjectRegistry(tmp_path/"db.sqlite3",[root])
    outside=tmp_path/"outside"; outside.mkdir()
    with pytest.raises(ProjectError,match="outside"): registry.register(name="x",path=str(outside))
    with pytest.raises(ProjectError,match="Git"): registry.register(name="x",path=str(root))
    with pytest.raises(ProjectError,match="repository root"): registry.register(name="x",path=str(project/"nested"))
    registry.register(name="Demo",path=str(project))
    with pytest.raises(ProjectError,match="already registered"): registry.register(name="Other",path=str(project))

def test_missing_repository_is_reported_without_deleting_record(tmp_path,repo):
    import shutil
    root,project=repo; registry=ProjectRegistry(tmp_path/"db.sqlite3",[root])
    item=registry.register(name="Demo",path=str(project)); shutil.rmtree(project)
    assert registry.connection(item["id"])["available"] is False
    assert registry.get(item["id"])["id"]==item["id"]

def test_revision_limit_is_bounded(tmp_path,repo):
    root,project=repo; registry=ProjectRegistry(tmp_path/"db.sqlite3",[root]); item=registry.register(name="Demo",path=str(project))
    with pytest.raises(ProjectError,match="between 1 and 100"): registry.revisions(item["id"],101)

def test_http_registration_revision_and_static_app(tmp_path,repo):
    root,project=repo; registry=ProjectRegistry(tmp_path/"db.sqlite3",[root])
    server=ThreadingHTTPServer(("127.0.0.1",0),create_handler(registry)); thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
    base="http://127.0.0.1:{}".format(server.server_port)
    try:
        body=json.dumps({"name":"HTTP Demo","path":str(project)}).encode()
        request=Request(base+"/api/projects",data=body,headers={"Content-Type":"application/json"},method="POST")
        with urlopen(request) as response:
            assert response.status==201; item=json.loads(response.read())["project"]
        with urlopen(base+"/api/projects/"+item["id"]+"/revisions?page=1&limit=50&refresh=0") as response:
            assert len(json.loads(response.read())["revisions"])==2
        with urlopen(base+"/") as response:
            page=response.read().decode()
            assert "项目空间" in page
            assert 'id="claude-sha" required disabled' in page
            assert "loadClaudeRevisions" in page
            assert "/revisions?page=1&limit=50&refresh=1" in page
            assert "sortRevisionsByTime" in page
            assert "select.selectedIndex=0" in page
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)

def test_http_invalid_project_returns_structured_400(tmp_path,repo):
    root,project=repo; registry=ProjectRegistry(tmp_path/"db.sqlite3",[root])
    server=ThreadingHTTPServer(("127.0.0.1",0),create_handler(registry)); thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
    try:
        body=json.dumps({"name":"bad","path":str(tmp_path)}).encode()
        request=Request("http://127.0.0.1:{}/api/projects".format(server.server_port),data=body,method="POST")
        with pytest.raises(HTTPError) as error: urlopen(request)
        assert error.value.code==400
        assert json.loads(error.value.read())["error"]["code"]=="invalid_project"
    finally:
        server.shutdown(); server.server_close(); thread.join(timeout=2)


def test_remote_inspection_uses_configured_git_access_and_detects_language(tmp_path, monkeypatch):
    registry = ProjectRegistry(tmp_path / "db.sqlite3", [tmp_path])

    def fake_run(args, **kwargs):
        if args[1] == "ls-remote":
            return "ref: refs/heads/main HEAD\n" + "a" * 40 + "\trefs/heads/main\n"
        if args[1] == "clone":
            target = Path(args[-1])
            target.mkdir(parents=True)
            (target / "pyproject.toml").write_text("[project]\nname='private-demo'\n", encoding="utf-8")
            (target / "requirements.txt").write_text("fastapi\n", encoding="utf-8")
            return ""
        raise AssertionError("Unexpected Git command: " + repr(args))

    monkeypatch.setattr(registry, "_run", fake_run)
    result = registry.inspect_remote("https://github.com/example/private-demo")
    assert result["default_branch"] == "main"
    assert result["selected_branch"] == "main"
    assert result["language"] == "Python"
    assert result["framework"] == "FastAPI"


def test_delete_unregisters_project_but_preserves_working_copy(tmp_path, repo):
    root, project = repo
    registry = ProjectRegistry(tmp_path / "db.sqlite3", [root])
    item = registry.register(name="Demo", path=str(project))
    removed = registry.delete(item["id"])
    assert removed["id"] == item["id"]
    assert project.is_dir()
    with pytest.raises(ProjectNotFoundError, match="Project was not found"):
        registry.get(item["id"])


def test_http_project_delete_preserves_local_clone(tmp_path, repo):
    root, project = repo
    registry = ProjectRegistry(tmp_path / "db.sqlite3", [root])
    item = registry.register(name="HTTP Demo", path=str(project))
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(registry))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        request = Request("http://127.0.0.1:{}/api/projects/{}".format(server.server_port, item["id"]), method="DELETE")
        with urlopen(request) as response:
            payload = json.loads(response.read())
            assert response.status == 200
            assert payload["working_copy_preserved"] is True
        assert project.is_dir()
        with pytest.raises(ProjectNotFoundError):
            registry.get(item["id"])
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_http_remote_inspection_endpoint_returns_branch_and_language(tmp_path):
    registry = ProjectRegistry(tmp_path / "db.sqlite3", [tmp_path])
    registry.inspect_remote = lambda repository_url, branch=None: {
        "repository_url": repository_url,
        "branches": ["main", "release/1.x"],
        "default_branch": "main",
        "selected_branch": branch or "main",
        "language": "Python",
        "framework": "FastAPI",
    }
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(registry))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        from urllib.parse import urlencode
        query = urlencode({"url": "https://github.com/example/private-demo", "branch": "release/1.x"})
        with urlopen("http://127.0.0.1:{}/api/git/inspect?{}".format(server.server_port, query)) as response:
            payload = json.loads(response.read())
        assert payload["default_branch"] == "main"
        assert payload["selected_branch"] == "release/1.x"
        assert payload["language"] == "Python"
        assert payload["framework"] == "FastAPI"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

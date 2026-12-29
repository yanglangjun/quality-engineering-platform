import json
import subprocess
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

import pytest

from api_discovery.projects import ProjectRegistry
from api_discovery.quality_assets import QualityAssetError, QualityAssetService
from api_discovery.web.server import create_handler


def git(path: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(path), *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def make_project(tmp_path: Path, *, field_type: str = "String"):
    allowed = tmp_path / "workspaces"
    project = allowed / "ruoyi-demo"
    source = project / "src/main/java/demo"
    source.mkdir(parents=True)
    git(project, "init", "-b", "main")
    git(project, "config", "user.name", "QE Test")
    git(project, "config", "user.email", "qe@example.test")
    (source / "UserDto.java").write_text(
        "package demo;\n"
        "import jakarta.validation.constraints.NotBlank;\n"
        "public class UserDto {\n"
        f"  @NotBlank private {field_type} name;\n"
        "}\n",
        encoding="utf-8",
    )
    (source / "UserController.java").write_text(
        "package demo;\n"
        "import org.springframework.web.bind.annotation.GetMapping;\n"
        "import org.springframework.web.bind.annotation.PathVariable;\n"
        "import org.springframework.web.bind.annotation.RequestMapping;\n"
        "import org.springframework.web.bind.annotation.RestController;\n"
        "@RestController\n"
        '@RequestMapping("/api/users")\n'
        "public class UserController {\n"
        '  @GetMapping("/{id}")\n'
        "  public UserDto getUser(@PathVariable Long id) { return null; }\n"
        "}\n",
        encoding="utf-8",
    )
    git(project, "add", ".")
    git(project, "commit", "-m", "initial ruoyi source")
    registry = ProjectRegistry(tmp_path / "platform" / "projects.sqlite3", [allowed])
    registered = registry.register(
        name="RuoYi Demo",
        path=str(project),
        language="Java",
        framework="SpringBoot",
    )
    service = QualityAssetService(registry, tmp_path / "platform" / "quality-assets")
    return project, source, registry, registered, service


def test_discovery_persists_api_schema_relationships_and_evidence(tmp_path):
    _, _, _, project, service = make_project(tmp_path)

    snapshot = service.discover(project["id"])

    assert snapshot["counts"]["apis"] == 1
    assert snapshot["counts"]["schemas"] == 1
    assert snapshot["counts"]["relationships"] >= 1
    summary = service.summary(project["id"])
    assert summary["available"] is True
    assert summary["snapshot"]["snapshot_id"] == snapshot["snapshot_id"]

    apis = service.list_assets(project["id"], "apis")
    assert apis["items"][0]["path"] == "/api/users/{id}"
    api = service.get_asset(project["id"], "apis", apis["items"][0]["id"])
    assert api["asset"]["operation"]["name"] == "getUser"
    assert any(item["relation"] == "api_response" for item in api["relationships"])
    assert api["asset"]["evidence"][0]["line_start"] == 10

    schemas = service.list_assets(project["id"], "schemas")
    assert schemas["items"][0]["name"] == "demo.UserDto"
    schema = service.get_asset(project["id"], "schemas", "demo.UserDto")
    assert schema["asset"]["fields"][0]["constraints"][0]["name"] == "NotBlank"
    assert schema["asset"]["fields"][0]["evidence"][0]["location"].endswith("UserDto.java")


def test_discovery_rejects_dirty_worktree_and_does_not_create_snapshot(tmp_path):
    project_path, _, _, project, service = make_project(tmp_path)
    (project_path / "uncommitted.txt").write_text("dirty", encoding="utf-8")

    with pytest.raises(QualityAssetError, match="working tree"):
        service.discover(project["id"])

    assert service.snapshots(project["id"])["snapshots"] == []


def test_revision_snapshots_compare_semantic_field_changes_and_impacts(tmp_path):
    project_path, source, _, project, service = make_project(tmp_path)
    before = service.discover(project["id"])

    dto = source / "UserDto.java"
    dto.write_text(dto.read_text(encoding="utf-8").replace("String name", "Long name"), encoding="utf-8")
    git(project_path, "add", ".")
    git(project_path, "commit", "-m", "change user name type")
    after = service.discover(project["id"])

    diff = service.compare(project["id"], before["snapshot_id"], after["snapshot_id"])
    assert diff["counts"]["modified"] >= 1
    assert any(item["asset_key"] == "field:" + project["id"] + ":demo.UserDto:name"
               for item in diff["changes"])
    assert any(item["asset_key"].startswith("api:" + project["id"] + ":")
               for item in diff["impacts"])
    restored = service.get_diff(project["id"], diff["diff_id"])
    assert restored["diff_id"] == diff["diff_id"]


def test_unknown_project_is_rejected(tmp_path):
    _, _, _, _, service = make_project(tmp_path)
    with pytest.raises(ValueError, match="Project was not found"):
        service.summary("00000000-0000-0000-0000-000000000000")


def test_http_discovery_asset_browse_and_snapshot_compare_routes(tmp_path):
    project_path, source, registry, project, service = make_project(tmp_path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(registry, service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:{}".format(server.server_port)
    prefix = base + "/api/projects/" + project["id"] + "/quality-assets"
    try:
        request = Request(prefix + "/discover", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(request) as response:
            first = json.loads(response.read())["snapshot"]
            assert response.status == 201
        with urlopen(prefix + "/apis") as response:
            api_items = json.loads(response.read())["items"]
            assert api_items[0]["path"] == "/api/users/{id}"
        with urlopen(prefix + "/schemas/demo.UserDto") as response:
            schema = json.loads(response.read())["asset"]
            assert schema["name"] == "demo.UserDto"

        dto = source / "UserDto.java"
        dto.write_text(dto.read_text(encoding="utf-8").replace("String name", "Long name"), encoding="utf-8")
        git(project_path, "add", ".")
        git(project_path, "commit", "-m", "change user name type")
        request = Request(prefix + "/discover", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(request) as response:
            second = json.loads(response.read())["snapshot"]
        body = json.dumps({"base_snapshot_id": first["snapshot_id"],
                           "head_snapshot_id": second["snapshot_id"]}).encode()
        request = Request(prefix + "/diffs", data=body, headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(request) as response:
            diff = json.loads(response.read())
            assert diff["counts"]["modified"] >= 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

import json
import subprocess
import sqlite3
from sqlalchemy import delete
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

import pytest

from api_discovery.projects import ProjectRegistry
from api_discovery.persistence.metadata import projects as projects_table
from api_discovery.persistence.project_registry_import import import_sqlite_project_registry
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
    assert api["asset"]["evidence"][0]["line_start"] == 9

    schemas = service.list_assets(project["id"], "schemas")
    assert schemas["items"][0]["name"] == "demo.UserDto"
    schema = service.get_asset(project["id"], "schemas", "demo.UserDto")
    assert schema["asset"]["fields"][0]["constraints"][0]["name"] == "NotBlank"
    assert schema["asset"]["fields"][0]["required"] is True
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


def test_legacy_java_typo_is_normalized_and_discovery_remains_available(tmp_path):
    _, _, registry, project, service = make_project(tmp_path)
    corrected = registry.update(project["id"], language="Jave", framework="SpringBoot")
    assert corrected["language"] == "Java"
    assert corrected["framework"] == "Spring Boot"
    assert corrected["test_branch"] == "main"
    assert service.discover(project["id"])["counts"]["apis"] == 1


def test_project_metadata_edit_and_branch_binding(tmp_path):
    _, _, registry, project, _ = make_project(tmp_path)
    updated = registry.update(
        project["id"], name="Corrected RuoYi", language="Java",
        framework="Spring Boot", notes="manual correction",
    )
    assert updated["name"] == "Corrected RuoYi"
    assert updated["notes"] == "manual correction"
    assert updated["test_branch"] == "main"
    assert registry.connection(project["id"])["test_branch"] == "main"


def test_remote_branch_listing_parses_default_and_nested_branch_names(tmp_path, monkeypatch):
    _, _, registry, _, _ = make_project(tmp_path)
    monkeypatch.setattr(
        registry, "_run",
        lambda args, **kwargs: (
            "ref: refs/heads/develop HEAD\n"
            "1111111111111111111111111111111111111111\trefs/heads/develop\n"
            "2222222222222222222222222222222222222222\trefs/heads/feature/user-api\n"
        ),
    )
    result = registry.remote_branches("https://example.test/org/repo.git")
    assert result == {
        "branches": ["develop", "feature/user-api"],
        "default_branch": "develop",
    }


def test_unified_asset_reference_resolves_api_and_schema_without_404(tmp_path):
    _, _, _, project, service = make_project(tmp_path)
    service.discover(project["id"])
    api_item = service.list_assets(project["id"], "apis")["items"][0]
    schema_item = service.list_assets(project["id"], "schemas")["items"][0]
    assert service.get_asset_reference(project["id"], api_item["id"])["asset_type"] == "apis"
    assert service.get_asset_reference(project["id"], schema_item["id"])["asset_type"] == "schemas"


def test_legacy_database_import_repairs_language_framework_and_branch(tmp_path):
    project_path, _, registry, project, _ = make_project(tmp_path)
    legacy = tmp_path / "legacy-projects.sqlite3"
    with registry.engine.begin() as connection:
        connection.execute(delete(projects_table).where(projects_table.c.project_id == project["id"]))
    with sqlite3.connect(legacy) as db:
        db.execute("""CREATE TABLE projects (
            project_id TEXT PRIMARY KEY, name TEXT NOT NULL, source_path TEXT NOT NULL UNIQUE,
            language TEXT, framework TEXT, notes TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
            source_type TEXT NOT NULL DEFAULT 'local', repository_url TEXT,
            default_branch TEXT, test_branch TEXT
        )""")
        db.execute(
            """INSERT INTO projects
            (project_id, name, source_path, language, framework, notes, created_at,
             source_type, repository_url, default_branch, test_branch)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (project["id"], project["name"], str(project_path), "Jave", "SpringBoot",
             project["notes"], project["created_at"], "local", None, None, None),
        )
    import_sqlite_project_registry(legacy, registry.engine)
    item = registry.get(project["id"])
    assert item["language"] == "Java"
    assert item["framework"] == "Spring Boot"
    assert item["test_branch"] == "main"


def test_discovery_rejects_checkout_outside_configured_test_branch(tmp_path):
    project_path, _, _, project, service = make_project(tmp_path)
    git(project_path, "branch", "feature/other")
    git(project_path, "switch", "feature/other")
    with pytest.raises(QualityAssetError, match="configured test branch"):
        service.discover(project["id"])


def test_project_branch_switch_requires_clean_worktree(tmp_path):
    project_path, _, registry, project, _ = make_project(tmp_path)
    git(project_path, "branch", "feature/other")
    (project_path / "dirty.txt").write_text("uncommitted", encoding="utf-8")
    with pytest.raises(ValueError, match="worktree changes"):
        registry.update(project["id"], test_branch="feature/other")


def test_http_project_edit_technology_catalog_and_unified_asset_lookup(tmp_path):
    _, _, registry, project, service = make_project(tmp_path)
    service.discover(project["id"])
    api_item = service.list_assets(project["id"], "apis")["items"][0]
    server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(registry, service))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:{}".format(server.server_port)
    try:
        with urlopen(base + "/api/technology-stacks") as response:
            catalog = json.loads(response.read())
            assert any(item["label"] == "Java" for item in catalog["languages"])
        with urlopen(base + "/api/projects/" + project["id"] + "/quality-assets/assets/" + api_item["id"]) as response:
            resolved = json.loads(response.read())
            assert resolved["asset_type"] == "apis"
        body = json.dumps({
            "name": "Corrected Project", "language": "Jave",
            "framework": "SpringBoot", "notes": "corrected metadata",
            "test_branch": "main",
        }).encode()
        request = Request(base + "/api/projects/" + project["id"], data=body,
                          headers={"Content-Type": "application/json"}, method="PUT")
        with urlopen(request) as response:
            updated = json.loads(response.read())["project"]
            assert updated["name"] == "Corrected Project"
            assert updated["language"] == "Java"
            assert updated["framework"] == "Spring Boot"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_git_clone_url_rejects_embedded_https_credentials(tmp_path):
    _, _, registry, _, _ = make_project(tmp_path)
    with pytest.raises(ValueError, match="Do not embed credentials"):
        registry.remote_branches("https://user:secret@example.test/org/repo.git")


def test_getter_validation_annotations_mark_declared_fields_required(tmp_path):
    project_path, source, registry, project, service = make_project(tmp_path)
    dto = source / "UserDto.java"
    dto.write_text(
        "package demo;\n"
        "import jakarta.validation.constraints.NotBlank;\n"
        "public class UserDto {\n"
        "  private String name;\n"
        "  @NotBlank(message = \"name is required\")\n"
        "  public String getName() { return name; }\n"
        "}\n",
        encoding="utf-8",
    )
    git(project_path, "add", ".")
    git(project_path, "commit", "-m", "add getter validation annotation")
    service.discover(project["id"])
    schema = service.get_asset(project["id"], "schemas", "demo.UserDto")
    field = next(item for item in schema["asset"]["fields"] if item["name"] == "name")
    assert field["required"] is True
    assert field["nullable"] is False
    assert any(item["name"] == "NotBlank" for item in field["constraints"])
    assert field["constraints"][-1]["message"] == "name is required"

import subprocess
from pathlib import Path

from api_discovery.projects import ProjectRegistry
from api_discovery.quality_assets import QualityAssetService


def git(path: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(path), *args],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


def make_python_project(tmp_path: Path):
    allowed = tmp_path / "workspaces"
    project_path = allowed / "fastapi-demo"
    project_path.mkdir(parents=True)
    git(project_path, "init", "-b", "main")
    git(project_path, "config", "user.name", "QE Test")
    git(project_path, "config", "user.email", "qe@example.test")
    (project_path / "models.py").write_text(
        "from pydantic import BaseModel, Field\n"
        "class UserBase(BaseModel):\n"
        "    active: bool = True\n"
        "class UserIn(UserBase):\n"
        "    name: str = Field(..., min_length=2, max_length=40)\n"
        "    age: int | None = None\n"
        "class UserOut(BaseModel):\n"
        "    id: int\n"
        "    name: str\n",
        encoding="utf-8",
    )
    (project_path / "main.py").write_text(
        "from fastapi import FastAPI\n"
        "from models import UserIn, UserOut\n"
        "app = FastAPI()\n"
        "@app.post('/users/{user_id}', response_model=UserOut)\n"
        "async def update_user(user_id: int, payload: UserIn):\n"
        "    return payload\n",
        encoding="utf-8",
    )
    git(project_path, "add", ".")
    git(project_path, "commit", "-m", "initial FastAPI source")
    registry = ProjectRegistry(tmp_path / "platform" / "projects.sqlite3", [allowed])
    project = registry.register(
        name="FastAPI Demo", path=str(project_path),
        language="Python", framework="FastAPI",
    )
    service = QualityAssetService(registry, tmp_path / "platform" / "quality-assets")
    return project_path, registry, project, service


def test_fastapi_discovery_persists_api_pydantic_schemas_and_relationships(tmp_path):
    _, _, project, service = make_python_project(tmp_path)

    snapshot = service.discover(project["id"])

    assert snapshot["counts"]["apis"] == 1
    assert snapshot["counts"]["schemas"] == 3
    assert snapshot["counts"]["relationships"] >= 2

    api_items = service.list_assets(project["id"], "apis")["items"]
    assert api_items[0]["path"] == "/users/{user_id}"
    assert api_items[0]["methods"] == ["POST"]
    api = service.get_asset(project["id"], "apis", api_items[0]["id"])
    assert api["asset"]["operation"]["name"] == "update_user"
    parameters = {item["name"]: item for item in api["asset"]["parameters"]}
    assert parameters["user_id"]["location"] == "path"
    assert parameters["payload"]["location"] == "body"
    assert parameters["payload"]["required"] is True
    assert {item["relation"] for item in api["relationships"]} >= {"api_request", "api_response"}
    assert any(item["location"].endswith("main.py") for item in api["asset"]["evidence"])

    schema = service.get_asset(project["id"], "schemas", "models.UserIn")["asset"]
    fields = {item["name"]: item for item in schema["fields"]}
    assert fields["name"]["required"] is True
    assert {item["name"] for item in fields["name"]["constraints"]} == {"min_length", "max_length"}
    assert fields["age"]["nullable"] is True
    assert fields["age"]["required"] is False
    assert fields["name"]["evidence"][0]["location"].endswith("models.py")
    assert schema["parent_schema_refs"] == ["models.UserBase"]
    assert any(
        item["relation"] == "inherits" and item["source_ref"] == "models.UserIn"
        for item in service.relationships(project["id"])["relationships"]
    )
    assert service.get_asset(project["id"], "schemas", "models.UserBase")["asset"]["fields"][0]["name"] == "active"


def test_fastapi_snapshots_compare_pydantic_contract_changes(tmp_path):
    project_path, _, project, service = make_python_project(tmp_path)
    before = service.discover(project["id"])

    models = project_path / "models.py"
    models.write_text(
        models.read_text(encoding="utf-8").replace("max_length=40", "max_length=80"),
        encoding="utf-8",
    )
    git(project_path, "add", ".")
    git(project_path, "commit", "-m", "increase user name length")
    after = service.discover(project["id"])

    diff = service.compare(project["id"], before["snapshot_id"], after["snapshot_id"])
    assert diff["counts"]["modified"] >= 1
    assert any("models.UserIn" in item["asset_key"] for item in diff["changes"])


def test_python_fastapi_scanner_skips_invalid_and_virtualenv_sources(tmp_path):
    _, registry, project, service = make_python_project(tmp_path)
    root = Path(registry.connection(project["id"])["path"])
    (root / "broken.py").write_text("def broken(:\\n", encoding="utf-8")
    virtualenv = root / ".venv" / "lib"
    virtualenv.mkdir(parents=True)
    (virtualenv / "routes.py").write_text(
        "from fastapi import FastAPI\\napp = FastAPI()\\n"
        "@app.get('/must-not-be-scanned')\\ndef hidden(): pass\\n",
        encoding="utf-8",
    )
    git(root, "add", "broken.py")
    git(root, "add", "-f", ".venv/lib/routes.py")
    git(root, "commit", "-m", "add invalid and virtualenv Python files")

    assert service.discover(project["id"])["counts"]["apis"] == 1

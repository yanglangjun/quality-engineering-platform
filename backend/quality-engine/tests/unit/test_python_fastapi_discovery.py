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
    (root / "broken.py").write_text("def broken(:\n", encoding="utf-8")
    virtualenv = root / ".venv" / "lib"
    virtualenv.mkdir(parents=True)
    (virtualenv / "routes.py").write_text(
        "from fastapi import FastAPI\napp = FastAPI()\n"
        "@app.get('/must-not-be-scanned')\ndef hidden(): pass\n",
        encoding="utf-8",
    )
    git(root, "add", "broken.py")
    git(root, "add", "-f", ".venv/lib/routes.py")
    git(root, "commit", "-m", "add invalid and virtualenv Python files")

    assert service.discover(project["id"])["counts"]["apis"] == 1


def test_fastapi_annotated_depends_optional_and_cross_module_inheritance(tmp_path):
    project_path, registry, project, service = make_python_project(tmp_path)
    (project_path / "base_models.py").write_text(
        "from pydantic import BaseModel\n"
        "class SharedBase(BaseModel):\n"
        "    shared_id: int\n",
        encoding="utf-8",
    )
    models = project_path / "models.py"
    models.write_text(
        models.read_text(encoding="utf-8")
        + "\nfrom base_models import SharedBase\n"
        + "from typing import Optional\n"
        + "import typing\n"
        + "class CrossModuleUser(SharedBase):\n"
        + "    optional_name: Optional[str] = None\n"
        + "    typed_optional: typing.Optional[int] = None\n"
        + "    union_value: str | int | None = None\n"
        + "    required_value: str = Field()\n",
        encoding="utf-8",
    )
    main = project_path / "main.py"
    main.write_text(
        main.read_text(encoding="utf-8")
        + "\nfrom typing import Annotated, Optional\n"
        + "from datetime import datetime\n"
        + "from fastapi import Depends, Query\n"
        + "def current_user(): return None\n"
        + "@app.get('/lookup/{item_id:int}')\n"
        + "async def lookup(item_id: int, q: Optional[str] = Query(), "
        + "filter_by: Annotated[str, Query()] = 'active', "
        + "current: UserIn = Depends(current_user), created_at: datetime = None):\n"
        + "    return {'item_id': item_id}\n",
        encoding="utf-8",
    )
    git(project_path, "add", ".")
    git(project_path, "commit", "-m", "add annotated dependency and cross-module models")

    snapshot = service.discover(project["id"])
    assert snapshot["counts"]["apis"] == 2
    inherited = service.get_asset(project["id"], "schemas", "models.CrossModuleUser")["asset"]
    assert inherited["parent_schema_refs"] == ["base_models.SharedBase"]
    fields = {item["name"]: item for item in inherited["fields"]}
    assert fields["optional_name"]["nullable"] is True
    assert fields["typed_optional"]["nullable"] is True
    assert fields["union_value"]["nullable"] is True
    assert fields["required_value"]["required"] is True

    api_items = service.list_assets(project["id"], "apis")["items"]
    lookup_item = next(item for item in api_items if item["path"] == "/lookup/{item_id:int}")
    lookup_api = service.get_asset(project["id"], "apis", lookup_item["id"])
    parameters = {item["name"]: item for item in lookup_api["asset"]["parameters"]}
    assert parameters["item_id"]["location"] == "path"
    assert parameters["q"]["location"] == "query"
    assert parameters["q"]["required"] is True
    assert parameters["filter_by"]["location"] == "query"
    assert parameters["filter_by"]["required"] is False
    assert parameters["current"]["location"] == "dependency"
    relations = lookup_api["relationships"]
    assert not any(item["target_ref"] == "models.UserIn" and item["relation"] == "api_request" for item in relations)


def test_python_parser_skips_unreadable_and_null_byte_sources(tmp_path):
    _, registry, project, service = make_python_project(tmp_path)
    root = Path(registry.connection(project["id"])["path"])
    (root / "null_byte.py").write_bytes(b"\x00")
    (root / "invalid_encoding.py").write_bytes(b"\xff\xfe\xfa")
    git(root, "add", "null_byte.py", "invalid_encoding.py")
    git(root, "commit", "-m", "add unreadable Python source files")
    assert service.discover(project["id"])["counts"]["apis"] == 1


def test_python_qualified_imports_annotated_defaults_and_helper_metadata(tmp_path):
    project_path, _, project, service = make_python_project(tmp_path)
    package = project_path / "pkg"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "base_models.py").write_text(
        "from pydantic import BaseModel\n"
        "class SharedBase(BaseModel):\n"
        "    shared_id: int\n",
        encoding="utf-8",
    )
    models = project_path / "models.py"
    models.write_text(
        models.read_text(encoding="utf-8")
        + "\nimport pkg.base_models\n"
        + "import pydantic\n"
        + "import pydantic.main\n"
        + "import pydantic as pyd\n"
        + "class PackageChild(pkg.base_models.SharedBase):\n"
        + "    factory_values: list[str] = Field(default_factory=list)\n"
        + "class QualifiedChild(pydantic.BaseModel):\n"
        + "    value: str\n"
        + "class MainQualifiedChild(pydantic.main.BaseModel):\n"
        + "    value: str\n"
        + "class AliasedChild(pyd.BaseModel):\n"
        + "    value: str\n",
        encoding="utf-8",
    )
    main = project_path / "main.py"
    main.write_text(
        main.read_text(encoding="utf-8")
        + "\nfrom typing import Annotated\n"
        + "from fastapi import Path, Query, Security\n"
        + "@app.get('/annotated-defaults')\n"
        + "def annotated_defaults(q: Annotated[str, Query(default='abc')], "
        + "required_path: str = Path(), token: str = Security(...)):\n"
        + "    return {'q': q}\n",
        encoding="utf-8",
    )
    git(project_path, "add", ".")
    git(project_path, "commit", "-m", "cover qualified imports and FastAPI helper defaults")

    service.discover(project["id"])
    package_child = service.get_asset(project["id"], "schemas", "models.PackageChild")["asset"]
    assert package_child["parent_schema_refs"] == ["pkg.base_models.SharedBase"]
    factory = next(item for item in package_child["fields"] if item["name"] == "factory_values")
    assert factory["required"] is False
    assert any(item["name"] == "default_factory" for item in factory["annotations"])
    for schema_name in ("models.QualifiedChild", "models.MainQualifiedChild", "models.AliasedChild"):
        assert service.get_asset(project["id"], "schemas", schema_name)["asset"]["fields"]

    api_item = next(
        item for item in service.list_assets(project["id"], "apis")["items"]
        if item["path"] == "/annotated-defaults"
    )
    api = service.get_asset(project["id"], "apis", api_item["id"])["asset"]
    parameters = {item["name"]: item for item in api["parameters"]}
    assert parameters["q"]["location"] == "query"
    assert parameters["q"]["required"] is False
    assert parameters["required_path"]["location"] == "path"
    assert parameters["required_path"]["required"] is True
    assert parameters["token"]["location"] == "dependency"
    assert parameters["token"]["required"] is True
    source_lines = main.read_text(encoding="utf-8").splitlines()
    expected_line = next(i for i, line in enumerate(source_lines, 1) if line.startswith("def annotated_defaults"))
    assert api["evidence"][0]["line_start"] == expected_line


def test_python_file_exclusion_is_relative_to_project_root(tmp_path):
    from api_discovery.adapters.python.fastapi_scanner import _python_files

    root = tmp_path / "build"
    (root / "src").mkdir(parents=True)
    (root / "src" / "routes.py").write_text("def visible(): pass\n", encoding="utf-8")
    (root / "venv" / "lib").mkdir(parents=True)
    (root / "venv" / "lib" / "hidden.py").write_text("def hidden(): pass\n", encoding="utf-8")

    files = {item.relative_to(root).as_posix() for item in _python_files(root)}
    assert "src/routes.py" in files
    assert "venv/lib/hidden.py" not in files


def test_python_package_init_relative_import_resolves_parent_model(tmp_path):
    project_path, _, project, service = make_python_project(tmp_path)
    package = project_path / "pkg"
    package.mkdir()
    (package / "__init__.py").write_text(
        "from .base_models import SharedBase\n"
        "class PackageChild(SharedBase):\n"
        "    package_value: str\n",
        encoding="utf-8",
    )
    (package / "base_models.py").write_text(
        "from pydantic import BaseModel\n"
        "class SharedBase(BaseModel):\n"
        "    shared_id: int\n",
        encoding="utf-8",
    )
    git(project_path, "add", ".")
    git(project_path, "commit", "-m", "cover package init relative model imports")

    service.discover(project["id"])
    child = service.get_asset(project["id"], "schemas", "pkg.PackageChild")["asset"]
    assert child["parent_schema_refs"] == ["pkg.base_models.SharedBase"]
    assert {field["name"] for field in child["fields"]} == {"package_value"}
    base = service.get_asset(project["id"], "schemas", "pkg.base_models.SharedBase")["asset"]
    assert any(field["name"] == "shared_id" for field in base["fields"])

import subprocess

from qep.projects import ProjectRegistry
from qep.requirements import RequirementNotFoundError, RequirementService


def test_requirement_version_requires_confirmation_and_is_immutable(postgres_engine, tmp_path):
    registry = ProjectRegistry(tmp_path / "registry", [tmp_path], engine=postgres_engine)
    project_path = tmp_path / "project"
    project_path.mkdir()
    subprocess.run(["git", "-C", str(project_path), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(project_path), "config", "user.name", "QEP Test"], check=True)
    subprocess.run(["git", "-C", str(project_path), "config", "user.email", "qep@example.test"], check=True)
    (project_path / "README.md").write_text("project\\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(project_path), "add", "README.md"], check=True)
    subprocess.run(["git", "-C", str(project_path), "commit", "-m", "initial"], check=True, capture_output=True)
    project = registry.register(name="Requirement Test", path=str(project_path))
    service = RequirementService(postgres_engine)
    draft = service.create(project["id"], title="Account API",
        description="The account API returns a resource.",
        acceptance_criteria=["Returns the requested account", "Rejects unknown identifiers"])
    assert draft["status"] == "draft"
    try:
        service.load_confirmed_snapshot(project["id"], draft["requirement_id"], 1)
    except RequirementNotFoundError:
        pass
    else:
        raise AssertionError("draft requirement must not be usable in verification")
    confirmed = service.confirm(project["id"], draft["requirement_id"], 1)
    assert confirmed["status"] == "confirmed"
    snapshot = service.load_confirmed_snapshot(project["id"], draft["requirement_id"], 1)
    assert snapshot["content_sha256"] == confirmed["content_sha256"]
    assert service.confirm(project["id"], draft["requirement_id"], 1)["content_sha256"] == snapshot["content_sha256"]
    assert service.list_for_project(project["id"])[0]["status"] == "confirmed"

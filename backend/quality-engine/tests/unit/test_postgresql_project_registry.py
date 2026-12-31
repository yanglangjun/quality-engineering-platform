import hashlib
import sqlite3
from uuid import uuid4
from datetime import datetime, timezone

import pytest
from sqlalchemy import select, delete

from api_discovery.persistence.metadata import projects
from api_discovery.persistence.project_registry_import import import_sqlite_project_registry


def create_legacy_database(path, project_id="project-legacy-1", source_path="/workspace/demo"):
    connection = sqlite3.connect(path)
    connection.execute(
        """CREATE TABLE projects (
            project_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            source_path TEXT NOT NULL UNIQUE,
            language TEXT,
            framework TEXT,
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            source_type TEXT NOT NULL DEFAULT 'local',
            repository_url TEXT,
            default_branch TEXT,
            test_branch TEXT
        )"""
    )
    connection.execute(
        """INSERT INTO projects
        (project_id, name, source_path, language, framework, notes, created_at,
         source_type, repository_url, default_branch, test_branch)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            project_id,
            "Legacy Demo",
            source_path,
            "jave",
            "springboot",
            "imported record",
            datetime(2026, 1, 2, tzinfo=timezone.utc).isoformat(),
            "clone",
            "https://github.com/example/demo",
            "main",
            "main",
        ),
    )
    connection.commit()
    connection.close()


def test_import_is_read_only_idempotent_and_preserves_identity(tmp_path, postgres_engine):
    source = tmp_path / "projects.sqlite3"
    project_id = str(uuid4())
    source_path = "/workspace/demo-" + project_id
    create_legacy_database(source, project_id, source_path)
    before = hashlib.sha256(source.read_bytes()).hexdigest()

    first = import_sqlite_project_registry(source, postgres_engine)
    second = import_sqlite_project_registry(source, postgres_engine)

    assert first["source_count"] == 1
    assert first["imported_count"] == 1
    assert first["already_imported_count"] == 0
    assert second["imported_count"] == 0
    assert second["already_imported_count"] == 1
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before

    with postgres_engine.connect() as connection:
        row = connection.execute(
            select(projects).where(projects.c.project_id == project_id)
        ).mappings().one()
    assert row["name"] == "Legacy Demo"
    assert row["language"] == "Java"
    assert row["framework"] == "Spring Boot"
    assert row["source_type"] == "clone"
    assert row["repository_url"] == "https://github.com/example/demo"


def test_import_rejects_conflicting_existing_project(tmp_path, postgres_engine):
    source = tmp_path / "projects.sqlite3"
    project_id = str(uuid4())
    source_path = "/workspace/demo-" + project_id
    create_legacy_database(source, project_id, source_path)
    with postgres_engine.begin() as connection:
        connection.execute(
            projects.insert().values(
                project_id=project_id,
                name="Different Project",
                source_path="/workspace/different-" + project_id,
                created_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
            )
        )
    with pytest.raises(ValueError, match="differs"):
        import_sqlite_project_registry(source, postgres_engine)
    with postgres_engine.begin() as connection:
        connection.execute(delete(projects).where(projects.c.project_id == project_id))


def test_import_requires_projects_table(tmp_path, postgres_engine):
    source = tmp_path / "empty.sqlite3"
    sqlite3.connect(source).close()
    with pytest.raises(ValueError, match="projects table"):
        import_sqlite_project_registry(source, postgres_engine)

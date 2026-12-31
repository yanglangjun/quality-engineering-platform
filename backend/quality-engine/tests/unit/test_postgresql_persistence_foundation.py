import pytest

from api_discovery.persistence import (
    DatabaseConfigurationError,
    create_database_engine,
    metadata,
    resolve_database_url,
)


def test_database_url_is_required(monkeypatch):
    monkeypatch.delenv("QE_DATABASE_URL", raising=False)
    with pytest.raises(DatabaseConfigurationError, match="must be configured"):
        resolve_database_url()


def test_database_url_rejects_sqlite_fallback():
    with pytest.raises(DatabaseConfigurationError, match="postgresql\\+psycopg"):
        resolve_database_url("sqlite:///./projects.sqlite3")


def test_database_url_requires_host_and_database():
    with pytest.raises(DatabaseConfigurationError, match="host and database"):
        resolve_database_url("postgresql+psycopg://user:pass@localhost")


def test_database_url_accepts_psycopg_postgresql():
    url = resolve_database_url("postgresql+psycopg://user:pass@localhost:5432/qep")
    assert url.drivername == "postgresql+psycopg"
    assert url.database == "qep"


def test_engine_creation_does_not_connect():
    engine = create_database_engine("postgresql+psycopg://user:pass@localhost:5432/qep")
    try:
        assert engine.url.drivername == "postgresql+psycopg"
        assert engine.pool._pre_ping is True
    finally:
        engine.dispose()


def test_initial_metadata_contains_project_registry():
    projects = metadata.tables["projects"]
    assert set(projects.columns.keys()) == {
        "project_id",
        "name",
        "source_path",
        "language",
        "framework",
        "notes",
        "created_at",
        "source_type",
        "repository_url",
        "default_branch",
        "test_branch",
    }

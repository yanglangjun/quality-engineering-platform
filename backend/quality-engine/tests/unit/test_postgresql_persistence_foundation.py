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

def test_p1_metadata_declares_complete_vertical_slice():
    expected = {
        "projects",
        "test_scenarios",
        "test_cases",
        "regression_plans",
        "regression_plan_items",
        "execution_tasks",
        "execution_task_attempts",
        "execution_task_events",
    }
    assert set(metadata.tables) == expected


def test_p1_metadata_enforces_project_scoped_relationships():
    scenarios = metadata.tables["test_scenarios"]
    cases = metadata.tables["test_cases"]
    plans = metadata.tables["regression_plans"]
    items = metadata.tables["regression_plan_items"]
    tasks = metadata.tables["execution_tasks"]

    assert {column.name for column in scenarios.primary_key.columns} == {
        "project_id",
        "scenario_id",
    }
    assert {column.name for column in cases.primary_key.columns} == {
        "project_id",
        "case_id",
    }
    assert {column.name for column in plans.primary_key.columns} == {
        "project_id",
        "plan_id",
    }
    assert {column.name for column in items.primary_key.columns} == {
        "project_id",
        "plan_id",
        "position",
    }
    assert any(
        {column.name for column in constraint.columns} == {"project_id", "scenario_id"}
        and [element.target_fullname for element in constraint.elements]
        == ["test_scenarios.project_id", "test_scenarios.scenario_id"]
        for constraint in cases.foreign_key_constraints
    )
    assert any(
        {column.name for column in constraint.columns} == {"project_id", "case_id"}
        and [element.target_fullname for element in constraint.elements]
        == ["test_cases.project_id", "test_cases.case_id"]
        for constraint in items.foreign_key_constraints
    )
    assert any(
        {column.name for column in constraint.columns} == {"project_id", "plan_id"}
        and [element.target_fullname for element in constraint.elements]
        == ["regression_plans.project_id", "regression_plans.plan_id"]
        for constraint in tasks.foreign_key_constraints
    )


def test_p1_queue_metadata_has_idempotency_and_active_attempt_guards():
    tasks = metadata.tables["execution_tasks"]
    attempts = metadata.tables["execution_task_attempts"]
    events = metadata.tables["execution_task_events"]

    assert any(
        constraint.name == "uq_execution_tasks_idempotency"
        for constraint in tasks.constraints
    )
    assert any(
        index.unique
        and index.name == "uq_execution_task_attempts_active"
        and index.dialect_options["postgresql"]["where"] is not None
        for index in attempts.indexes
    )
    assert any(
        constraint.name == "uq_execution_task_events_sequence"
        for constraint in events.constraints
    )



def test_p1_migration_installs_all_tables_and_queue_indexes(postgres_engine):
    from sqlalchemy import inspect

    inspector = inspect(postgres_engine)
    expected_tables = {
        "test_scenarios",
        "test_cases",
        "regression_plans",
        "regression_plan_items",
        "execution_tasks",
        "execution_task_attempts",
        "execution_task_events",
    }
    assert expected_tables.issubset(set(inspector.get_table_names()))

    attempt_indexes = {
        index["name"]: index for index in inspector.get_indexes("execution_task_attempts")
    }
    assert "uq_execution_task_attempts_active" in attempt_indexes
    assert attempt_indexes["uq_execution_task_attempts_active"]["unique"] is True

    task_indexes = {
        index["name"]: index for index in inspector.get_indexes("execution_tasks")
    }
    assert "ix_execution_tasks_queue" in task_indexes
    assert "ix_execution_tasks_lease" in task_indexes

import pytest
from sqlalchemy import delete

from api_discovery.persistence import create_database_engine
from api_discovery.persistence.metadata import (
    execution_task_attempts,
    execution_task_events,
    execution_tasks,
    projects,
    regression_plan_items,
    regression_plans,
    test_cases,
    test_scenarios,
)


_PROJECT_SCOPED_TABLES_CHILD_FIRST = (
    execution_task_events,
    execution_task_attempts,
    execution_tasks,
    regression_plan_items,
    regression_plans,
    test_cases,
    test_scenarios,
    projects,
)


def _clear_project_data(connection):
    for table in _PROJECT_SCOPED_TABLES_CHILD_FIRST:
        connection.execute(delete(table))


@pytest.fixture(scope="session")
def postgres_engine():
    engine = create_database_engine()
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def isolate_project_registry(postgres_engine):
    # Project Registry is a shared integration resource in the CI PostgreSQL
    # database. Each test starts and ends with an empty registry table.
    with postgres_engine.begin() as connection:
        _clear_project_data(connection)
    yield
    with postgres_engine.begin() as connection:
        connection.execute(delete(projects))

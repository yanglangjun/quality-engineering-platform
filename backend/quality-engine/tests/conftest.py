import pytest
from sqlalchemy import delete

from api_discovery.persistence import create_database_engine
from api_discovery.persistence.metadata import (
    human_decisions, projects, requirement_versions, requirements,
    verification_dispatch_outbox, verification_evidence, verification_reports,
    verification_runs, verification_task_events, verification_tasks,
)

_TABLES_CHILD_FIRST = (
    human_decisions, verification_evidence, verification_reports,
    verification_task_events, verification_runs, verification_dispatch_outbox,
    verification_tasks, requirement_versions, requirements, projects,
)


@pytest.fixture(scope="session")
def postgres_engine():
    engine = create_database_engine()
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def isolate_project_registry(postgres_engine):
    with postgres_engine.begin() as connection:
        for table in _TABLES_CHILD_FIRST:
            connection.execute(delete(table))
    yield
    with postgres_engine.begin() as connection:
        for table in _TABLES_CHILD_FIRST:
            connection.execute(delete(table))

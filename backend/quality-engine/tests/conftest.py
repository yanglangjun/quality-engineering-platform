import pytest
from sqlalchemy import delete

from api_discovery.persistence import create_database_engine
from api_discovery.persistence.metadata import projects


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
        connection.execute(delete(projects))
    yield
    with postgres_engine.begin() as connection:
        connection.execute(delete(projects))

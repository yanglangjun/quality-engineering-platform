import pytest
from sqlalchemy import delete

from api_discovery.persistence import create_database_engine
from api_discovery.persistence.metadata import projects


@pytest.fixture
def postgres_engine():
    engine = create_database_engine()
    with engine.begin() as connection:
        connection.execute(delete(projects).where(projects.c.project_id.like("project-legacy-%")))
    try:
        yield engine
    finally:
        with engine.begin() as connection:
            connection.execute(delete(projects).where(projects.c.project_id.like("project-legacy-%")))
        engine.dispose()

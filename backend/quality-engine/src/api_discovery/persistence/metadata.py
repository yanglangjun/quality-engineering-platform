"""SQLAlchemy Core metadata for QEP's relational schema."""

from sqlalchemy import (
    Column,
    DateTime,
    Index,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)

metadata = MetaData(
    naming_convention={
        "ix": "ix_%(table_name)s_%(column_0_name)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    }
)

projects = Table(
    "projects",
    metadata,
    Column("project_id", String(36), primary_key=True),
    Column("name", String(120), nullable=False),
    Column("source_path", Text, nullable=False),
    Column("language", String(50)),
    Column("framework", String(100)),
    Column("notes", Text, nullable=False, server_default=""),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("source_type", String(20), nullable=False, server_default="local"),
    Column("repository_url", Text),
    Column("default_branch", String(250)),
    Column("test_branch", String(250)),
    UniqueConstraint("source_path", name="uq_projects_source_path"),
)

Index("ix_projects_created_at", projects.c.created_at)


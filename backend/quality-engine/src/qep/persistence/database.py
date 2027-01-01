"""PostgreSQL engine configuration and connection helpers.

Importing this module never opens a database connection. The application must
explicitly construct an engine from QE_DATABASE_URL at its composition root.
"""

from __future__ import annotations

import os
from typing import Any

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


class DatabaseConfigurationError(ValueError):
    """Raised when the platform database configuration is absent or unsafe."""


def resolve_database_url(database_url: str | URL | None = None) -> URL:
    """Resolve and validate the configured PostgreSQL URL.

    The production persistence boundary intentionally rejects SQLite URLs so
    a missing PostgreSQL configuration cannot silently fall back to a local DB.
    """

    raw = database_url if database_url is not None else os.environ.get("QE_DATABASE_URL")
    if raw is None or not str(raw).strip():
        raise DatabaseConfigurationError("QE_DATABASE_URL must be configured")

    try:
        url = raw if isinstance(raw, URL) else make_url(str(raw).strip())
    except (ArgumentError, TypeError, ValueError) as exc:
        raise DatabaseConfigurationError("QE_DATABASE_URL is not a valid SQLAlchemy URL") from exc

    if url.drivername != "postgresql+psycopg":
        raise DatabaseConfigurationError(
            "QE_DATABASE_URL must use the postgresql+psycopg driver"
        )
    if not url.host or not url.database:
        raise DatabaseConfigurationError(
            "QE_DATABASE_URL must include a PostgreSQL host and database name"
        )
    return url


def create_database_engine(
    database_url: str | URL | None = None,
    **engine_options: Any,
) -> Engine:
    """Create a PostgreSQL engine without connecting until first use."""

    url = resolve_database_url(database_url)
    options = {"pool_pre_ping": True}
    options.update(engine_options)
    return create_engine(url, **options)


def check_database(engine: Engine) -> None:
    """Raise the underlying SQLAlchemy error if PostgreSQL is not reachable."""

    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

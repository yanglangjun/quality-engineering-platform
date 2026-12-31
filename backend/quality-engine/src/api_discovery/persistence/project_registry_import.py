"""Read-only, restartable import of the legacy SQLite Project Registry."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import subprocess
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine

from .database import create_database_engine
from .metadata import projects


def _created_at(value: Any) -> datetime:
    if isinstance(value, datetime):
        result = value
    else:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)
    return result.astimezone(timezone.utc)


def _normalize_language(value: Any) -> str | None:
    if value is None:
        return None
    label = str(value).strip()
    if label.casefold() in {"jave", "jvm"}:
        return "Java"
    return label or None


def _normalize_framework(value: Any) -> str | None:
    if value is None:
        return None
    label = str(value).strip()
    normalized = label.casefold().replace(" ", "")
    if normalized in {"springboot", "spring-mvc", "springmvc", "spring"}:
        return "Spring Boot"
    return label or None


def _legacy_test_branch(source_path: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", source_path, "branch", "--show-current"],
            capture_output=True,
            check=True,
            text=True,
            timeout=10,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def import_sqlite_project_registry(source: str | Path, engine: Engine) -> dict[str, int | str]:
    """Import SQLite rows without modifying the source database.

    The import is idempotent by project_id. A conflicting project_id with
    different content is rejected rather than overwritten.
    """

    source_path = Path(source).expanduser().resolve(strict=True)
    if not source_path.is_file():
        raise ValueError("SQLite Project Registry source must be a file")

    connection = sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='projects'"
        ).fetchone()
        if exists is None:
            raise ValueError("SQLite source does not contain a projects table")
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(projects)")}
        required = {"project_id", "name", "source_path", "created_at"}
        missing = required - columns
        if missing:
            raise ValueError("SQLite projects table is missing required columns: " + ", ".join(sorted(missing)))
        rows = connection.execute("SELECT * FROM projects ORDER BY project_id").fetchall()
        imported = 0
        skipped = 0
        with engine.begin() as target:
            for row in rows:
                value = {
                    "project_id": str(row["project_id"]),
                    "name": str(row["name"]),
                    "source_path": str(row["source_path"]),
                    "language": _normalize_language(row["language"]) if "language" in columns else None,
                    "framework": _normalize_framework(row["framework"]) if "framework" in columns else None,
                    "notes": str(row["notes"] or "") if "notes" in columns else "",
                    "created_at": _created_at(row["created_at"]),
                    "source_type": str(row["source_type"] or "local") if "source_type" in columns else "local",
                    "repository_url": row["repository_url"] if "repository_url" in columns else None,
                    "default_branch": row["default_branch"] if "default_branch" in columns else None,
                    "test_branch": (row["test_branch"] if "test_branch" in columns else None) or _legacy_test_branch(str(row["source_path"])),
                }
                result = target.execute(
                    pg_insert(projects)
                    .values(**value)
                    .on_conflict_do_nothing(index_elements=[projects.c.project_id])
                )
                if result.rowcount == 1:
                    imported += 1
                    continue

                existing = target.execute(
                    select(projects).where(projects.c.project_id == value["project_id"])
                ).mappings().one_or_none()
                if existing is None:
                    raise ValueError(
                        "Project Registry import conflict: source_path is already owned by another project_id "
                        + value["source_path"]
                    )
                comparable = dict(existing)
                comparable["created_at"] = _created_at(comparable["created_at"])
                if comparable != value:
                    raise ValueError(
                        "Project Registry import conflict: existing PostgreSQL record differs for project_id "
                        + value["project_id"]
                    )
                skipped += 1
        return {
            "source": str(source_path),
            "source_count": len(rows),
            "imported_count": imported,
            "already_imported_count": skipped,
        }
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Import the legacy SQLite Project Registry into QEP PostgreSQL.")
    parser.add_argument(
        "--source",
        default=".workspace/platform/projects.sqlite3",
        help="Path to the legacy SQLite projects.sqlite3 file (opened read-only).",
    )
    args = parser.parse_args()
    engine = create_database_engine()
    try:
        result = import_sqlite_project_registry(args.source, engine)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()

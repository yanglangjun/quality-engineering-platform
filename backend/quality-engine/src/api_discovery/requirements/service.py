"""Versioned business requirements and immutable confirmation snapshots."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError

from api_discovery.persistence.metadata import requirements, requirement_versions


class RequirementError(ValueError):
    pass


class RequirementNotFoundError(RequirementError):
    pass


def _canonical(value: dict) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _snapshot(row: dict) -> dict:
    value = {
        "requirement_id": row["requirement_id"],
        "version": str(row["version"]),
        "title": row["title"],
        "description": row["description"],
        "acceptance_criteria": list(row["acceptance_criteria"]),
    }
    value["content_sha256"] = hashlib.sha256(_canonical(value)).hexdigest()
    return value


class RequirementService:
    def __init__(self, engine):
        self.engine = engine

    @staticmethod
    def _validate(title, description, criteria):
        if not isinstance(title, str) or not title.strip() or len(title) > 240:
            raise RequirementError("title must contain 1 to 240 characters")
        if not isinstance(description, str) or len(description) > 20000:
            raise RequirementError("description must not exceed 20000 characters")
        if (not isinstance(criteria, list) or not criteria or len(criteria) > 200
                or any(not isinstance(item, str) or not item.strip() or len(item) > 8000 for item in criteria)):
            raise RequirementError("acceptance_criteria must contain 1 to 200 non-empty strings")
        return title.strip(), description, [item.strip() for item in criteria]

    def create(self, project_id: str, *, title: str, description: str = "", acceptance_criteria: list[str]) -> dict:
        title, description, criteria = self._validate(title, description, acceptance_criteria)
        requirement_id = str(uuid4())
        now = datetime.now(timezone.utc)
        snapshot = {
            "requirement_id": requirement_id, "version": "1", "title": title,
            "description": description, "acceptance_criteria": criteria,
        }
        digest = hashlib.sha256(_canonical(snapshot)).hexdigest()
        try:
            with self.engine.begin() as connection:
                connection.execute(insert(requirements).values(
                    project_id=project_id, requirement_id=requirement_id,
                    latest_version=1, created_at=now, updated_at=now,
                ))
                connection.execute(insert(requirement_versions).values(
                    project_id=project_id, requirement_id=requirement_id, version=1,
                    title=title, description=description, acceptance_criteria=criteria,
                    content_sha256=digest, status="draft", created_at=now,
                ))
        except IntegrityError as exc:
            raise RequirementError("project does not exist or requirement could not be created") from exc
        return {**snapshot, "content_sha256": digest, "status": "draft", "created_at": now.isoformat()}

    def confirm(self, project_id: str, requirement_id: str, version: int) -> dict:
        with self.engine.begin() as connection:
            row = connection.execute(select(requirement_versions).where(
                requirement_versions.c.project_id == project_id,
                requirement_versions.c.requirement_id == requirement_id,
                requirement_versions.c.version == version,
            )).mappings().first()
            if row is None:
                raise RequirementNotFoundError("requirement version was not found")
            if row["status"] == "confirmed":
                return {**_snapshot(dict(row)), "status": "confirmed", "confirmed_at": row["confirmed_at"].isoformat()}
            now = datetime.now(timezone.utc)
            connection.execute(update(requirement_versions).where(
                requirement_versions.c.project_id == project_id,
                requirement_versions.c.requirement_id == requirement_id,
                requirement_versions.c.version == version,
                requirement_versions.c.status == "draft",
            ).values(status="confirmed", confirmed_at=now))
            updated = connection.execute(select(requirement_versions).where(
                requirement_versions.c.project_id == project_id,
                requirement_versions.c.requirement_id == requirement_id,
                requirement_versions.c.version == version,
            )).mappings().one()
            return {**_snapshot(dict(updated)), "status": "confirmed", "confirmed_at": now.isoformat()}

    def load_confirmed_snapshot(self, project_id: str, requirement_id: str, version: int) -> dict:
        with self.engine.connect() as connection:
            row = connection.execute(select(requirement_versions).where(
                requirement_versions.c.project_id == project_id,
                requirement_versions.c.requirement_id == requirement_id,
                requirement_versions.c.version == version,
                requirement_versions.c.status == "confirmed",
            )).mappings().first()
        if row is None:
            raise RequirementNotFoundError("confirmed requirement version was not found")
        return _snapshot(dict(row))

    def list_for_project(self, project_id: str) -> list[dict]:
        with self.engine.connect() as connection:
            rows = connection.execute(select(requirement_versions).where(
                requirement_versions.c.project_id == project_id,
            ).order_by(requirement_versions.c.created_at.desc())).mappings().all()
        return [{**_snapshot(dict(row)), "status": row["status"],
                 "created_at": row["created_at"].isoformat(),
                 "confirmed_at": row["confirmed_at"].isoformat() if row["confirmed_at"] else None}
                for row in rows]

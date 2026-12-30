"""Immutable project revisions and quality-asset snapshot models."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from api_discovery.models import ApiAsset, ObjectSchema, SchemaDiagnostic
from api_discovery.models.relationships import EffectiveObjectSchema, SchemaRelationship

SNAPSHOT_FORMAT_VERSION = 1


@dataclass(frozen=True, slots=True)
class ProjectRevision:
    project_id: str
    revision: str
    branch: str | None = None
    repository_url: str | None = None
    parent_revision: str | None = None
    captured_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    immutable: bool = True

    def __post_init__(self) -> None:
        if not self.project_id.strip() or not self.revision.strip():
            raise ValueError("project_id and revision must not be empty")
        if self.immutable and len(self.revision) not in {40, 64}:
            raise ValueError("immutable revisions must be full 40- or 64-character commit IDs")


@dataclass(frozen=True, slots=True)
class QualityAssetSnapshot:
    snapshot_id: str
    project_id: str
    revision: ProjectRevision
    apis: tuple[ApiAsset, ...]
    schemas: tuple[ObjectSchema, ...]
    effective_schemas: tuple[EffectiveObjectSchema, ...]
    relationships: tuple[SchemaRelationship, ...]
    diagnostics: tuple[SchemaDiagnostic, ...]
    asset_fingerprints: dict[str, str]
    content_fingerprint: str
    snapshot_schema_version: int = SNAPSHOT_FORMAT_VERSION
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        if self.project_id != self.revision.project_id:
            raise ValueError("snapshot and revision project IDs must match")
        if self.snapshot_schema_version != SNAPSHOT_FORMAT_VERSION:
            raise ValueError("unsupported snapshot schema version")
        if not self.snapshot_id or not self.content_fingerprint:
            raise ValueError("snapshot_id and content_fingerprint must not be empty")

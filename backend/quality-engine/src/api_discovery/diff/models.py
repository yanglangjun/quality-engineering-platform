"""Structured asset changes and impact paths."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from api_discovery.models import Evidence


@dataclass(frozen=True, slots=True)
class FieldChange:
    path: str
    before: Any = None
    after: Any = None


@dataclass(frozen=True, slots=True)
class AssetChange:
    change_id: str
    asset_type: str
    asset_key: str
    change_type: str
    before_fingerprint: str | None = None
    after_fingerprint: str | None = None
    before_evidence: tuple[Evidence, ...] = ()
    after_evidence: tuple[Evidence, ...] = ()
    details: tuple[FieldChange, ...] = ()


@dataclass(frozen=True, slots=True)
class ImpactPath:
    asset_key: str
    direct: bool
    path: tuple[str, ...]
    relations: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class QualityDiff:
    diff_id: str
    project_id: str
    base_snapshot_id: str
    head_snapshot_id: str
    changes: tuple[AssetChange, ...]
    impacts: tuple[ImpactPath, ...]
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def counts(self) -> dict[str, int]:
        return {kind: sum(1 for item in self.changes if item.change_type == kind)
                for kind in ("added", "removed", "modified")}

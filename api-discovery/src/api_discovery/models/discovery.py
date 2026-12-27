"""Metadata describing one discovery run."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum

from .api_asset import ApiAsset


class DiscoveryStatus(str, Enum):
    COMPLETED = "completed"
    COMPLETED_WITH_WARNINGS = "completed_with_warnings"
    FAILED = "failed"


@dataclass(slots=True)
class DiscoveryResult:
    discovery_id: str
    project_id: str
    adapter: str
    status: DiscoveryStatus = DiscoveryStatus.COMPLETED
    assets: list[ApiAsset] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime | None = None

    def finish(self) -> None:
        if self.errors and not self.assets:
            self.status = DiscoveryStatus.FAILED
        elif self.warnings or self.errors:
            self.status = DiscoveryStatus.COMPLETED_WITH_WARNINGS
        else:
            self.status = DiscoveryStatus.COMPLETED
        self.completed_at = datetime.now(timezone.utc)

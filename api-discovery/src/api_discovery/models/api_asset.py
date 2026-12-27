"""Canonical API asset models shared by all discovery adapters."""

from dataclasses import dataclass, field
from typing import Any

from .evidence import Evidence


@dataclass(frozen=True, slots=True)
class DeprecationInfo:
    """Source-backed details explaining why an API is deprecated."""

    reason: str | None = None
    replacement: str | None = None
    evidence: tuple[Evidence, ...] = ()


@dataclass(frozen=True, slots=True)
class ApiEndpoint:
    path: str
    http_methods: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.path.startswith("/"):
            raise ValueError("API path must start with '/'")
        methods = tuple(sorted({method.upper() for method in self.http_methods}))
        if not methods:
            raise ValueError("At least one HTTP method is required")
        object.__setattr__(self, "http_methods", methods)


@dataclass(frozen=True, slots=True)
class ApiOperation:
    name: str
    controller: str | None = None
    summary: str | None = None


@dataclass(frozen=True, slots=True)
class ApiParameter:
    name: str
    location: str
    required: bool | None = None
    data_type: str | None = None
    description: str | None = None


@dataclass(frozen=True, slots=True)
class SecurityInfo:
    authentication_required: bool | None = None
    permissions: tuple[str, ...] = ()
    evidence: tuple[Evidence, ...] = ()


@dataclass(frozen=True, slots=True)
class ApiSource:
    language: str | None
    framework: str | None
    adapter: str
    revision: str | None = None


@dataclass(frozen=True, slots=True)
class ApiAsset:
    api_id: str
    project_id: str
    endpoint: ApiEndpoint
    operation: ApiOperation
    source: ApiSource
    security: SecurityInfo = field(default_factory=SecurityInfo)
    parameters: tuple[ApiParameter, ...] = ()
    evidence: tuple[Evidence, ...] = ()
    confidence: str = "medium"
    lifecycle_status: str = "active"
    deprecation: DeprecationInfo | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.api_id.strip() or not self.project_id.strip():
            raise ValueError("api_id and project_id must not be empty")
        if self.confidence not in {"high", "medium", "low"}:
            raise ValueError("confidence must be high, medium, or low")
        if self.lifecycle_status not in {"active", "deprecated"}:
            raise ValueError("lifecycle_status must be active or deprecated")
        if self.lifecycle_status == "active" and self.deprecation is not None:
            raise ValueError("active APIs must not include deprecation details")

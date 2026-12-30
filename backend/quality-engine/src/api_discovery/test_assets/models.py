"""Persistent, revision-aware test design assets.

Test assets describe intended verification; they do not execute tests or claim outcomes.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
import re


TEST_ASSET_FORMAT_VERSION = 1
_ASSET_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def validate_asset_id(value: str, field_name: str = "asset_id") -> None:
    """Reject IDs that could escape or alias the repository filename namespace."""
    if not isinstance(value, str) or not _ASSET_ID_PATTERN.fullmatch(value) or value in {".", ".."}:
        raise ValueError(f"{field_name} must be 1-128 characters: letters, digits, dot, underscore, or hyphen; it must start with a letter or digit")
_SCENARIO_STATUSES = {"draft", "in_review", "approved", "retired"}
_CASE_STATUSES = {"draft", "in_review", "approved", "retired"}
_STEP_KINDS = {"http_request", "setup", "teardown", "assertion", "custom"}
_ASSERTION_OPERATORS = {"equals", "not_equals", "contains", "not_contains", "exists", "not_exists",
    "greater_than", "greater_than_or_equal", "less_than", "less_than_or_equal", "matches", "is_true", "is_false"}


@dataclass(frozen=True, slots=True)
class TestStep:
    """One declarative step in a test case; execution semantics belong to executors."""
    __test__ = False
    step_id: str
    kind: str
    name: str
    config: dict[str, Any] = field(default_factory=dict)
    order: int = 0

    def __post_init__(self) -> None:
        if not self.step_id.strip() or not self.name.strip():
            raise ValueError("step_id and name must not be empty")
        if self.kind not in _STEP_KINDS:
            raise ValueError(f"unsupported test step kind: {self.kind}")
        if self.order < 0:
            raise ValueError("step order must be >= 0")


@dataclass(frozen=True, slots=True)
class TestAssertion:
    """A deterministic assertion declaration, not an assertion result."""
    __test__ = False
    assertion_id: str
    actual: str
    operator: str
    expected: Any = None
    message: str | None = None

    def __post_init__(self) -> None:
        if not self.assertion_id.strip() or not self.actual.strip():
            raise ValueError("assertion_id and actual must not be empty")
        if self.operator not in _ASSERTION_OPERATORS:
            raise ValueError(f"unsupported assertion operator: {self.operator}")


@dataclass(frozen=True, slots=True)
class TestScenario:
    """A reviewable test intent linked to discovered quality assets and risks."""
    __test__ = False
    scenario_id: str
    project_id: str
    name: str
    objective: str
    api_refs: tuple[str, ...] = ()
    schema_refs: tuple[str, ...] = ()
    risk_refs: tuple[str, ...] = ()
    requirement_refs: tuple[str, ...] = ()
    revision_refs: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    status: str = "draft"
    description: str | None = None
    source_analysis_id: str | None = None
    source_proposal_id: str | None = None
    source_diff_id: str | None = None
    source_context_fingerprint: str | None = None
    evidence_refs: tuple[str, ...] = ()
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        validate_asset_id(self.scenario_id, "scenario_id")
        if not self.project_id.strip():
            raise ValueError("project_id must not be empty")
        if not self.name.strip() or not self.objective.strip():
            raise ValueError("scenario name and objective must not be empty")
        if self.status not in _SCENARIO_STATUSES:
            raise ValueError(f"unsupported scenario status: {self.status}")
        for name in ("api_refs", "schema_refs", "risk_refs", "requirement_refs", "revision_refs", "tags", "evidence_refs"):
            values = tuple(getattr(self, name))
            if any(not value.strip() for value in values):
                raise ValueError(f"{name} must not contain empty values")
            object.__setattr__(self, name, tuple(sorted(set(values))))


@dataclass(frozen=True, slots=True)
class TestCase:
    """A reusable test case definition scoped to a project and optional revisions."""
    __test__ = False
    case_id: str
    project_id: str
    scenario_id: str
    name: str
    objective: str
    steps: tuple[TestStep, ...]
    assertions: tuple[TestAssertion, ...] = ()
    api_refs: tuple[str, ...] = ()
    schema_refs: tuple[str, ...] = ()
    risk_refs: tuple[str, ...] = ()
    requirement_refs: tuple[str, ...] = ()
    revision_refs: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    status: str = "draft"
    priority: str = "normal"
    preconditions: tuple[str, ...] = ()
    test_data: dict[str, Any] = field(default_factory=dict)
    description: str | None = None
    source_analysis_id: str | None = None
    source_proposal_id: str | None = None
    source_diff_id: str | None = None
    source_context_fingerprint: str | None = None
    evidence_refs: tuple[str, ...] = ()
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        validate_asset_id(self.case_id, "case_id")
        validate_asset_id(self.scenario_id, "scenario_id")
        if not self.project_id.strip():
            raise ValueError("project_id must not be empty")
        if not self.name.strip() or not self.objective.strip():
            raise ValueError("case name and objective must not be empty")
        if self.status not in _CASE_STATUSES:
            raise ValueError(f"unsupported test case status: {self.status}")
        if self.priority not in {"low", "normal", "high", "critical"}:
            raise ValueError("priority must be low, normal, high, or critical")
        if not self.steps:
            raise ValueError("a test case must contain at least one step")
        step_ids = [step.step_id for step in self.steps]
        if len(step_ids) != len(set(step_ids)):
            raise ValueError("step IDs must be unique within a test case")
        orders = [step.order for step in self.steps]
        if len(orders) != len(set(orders)):
            raise ValueError("step order values must be unique within a test case")
        assertion_ids = [item.assertion_id for item in self.assertions]
        if len(assertion_ids) != len(set(assertion_ids)):
            raise ValueError("assertion IDs must be unique within a test case")
        object.__setattr__(self, "steps", tuple(sorted(self.steps, key=lambda item: item.order)))
        for name in ("api_refs", "schema_refs", "risk_refs", "requirement_refs", "revision_refs", "tags", "preconditions", "evidence_refs"):
            values = tuple(getattr(self, name))
            if any(not value.strip() for value in values):
                raise ValueError(f"{name} must not contain empty values")
            object.__setattr__(self, name, tuple(sorted(set(values))))
        if self.status == "approved" and not self.assertions:
            raise ValueError("approved test cases must define at least one assertion")

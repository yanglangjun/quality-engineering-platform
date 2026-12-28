"""Derived schema projections and source-backed quality-asset relationships."""
from dataclasses import dataclass
from .evidence import Evidence
from .schema import FieldSchema, SchemaDiagnostic


@dataclass(frozen=True, slots=True)
class EffectiveObjectSchema:
    """Inherited field view; source ObjectSchema declarations remain unchanged."""
    schema_ref: str
    fields: tuple[FieldSchema, ...]
    diagnostics: tuple[SchemaDiagnostic, ...] = ()


@dataclass(frozen=True, slots=True)
class SchemaRelationship:
    source_ref: str
    target_ref: str
    relation: str
    evidence: tuple[Evidence, ...] = ()
    confidence: str = "high"
    diagnostics: tuple[SchemaDiagnostic, ...] = ()

    def __post_init__(self) -> None:
        if self.relation not in {"inherits", "field_type", "collection_item", "map_value", "api_request", "api_response", "api_parameter", "api_path_parameter", "api_query_parameter", "unresolved_type"}:
            raise ValueError("unsupported schema relationship")
        if self.confidence not in {"high", "medium", "low"}:
            raise ValueError("unsupported relationship confidence")

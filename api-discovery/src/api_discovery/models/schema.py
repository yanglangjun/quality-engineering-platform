"""Technology-neutral request/response schema models for API assets."""

from dataclasses import asdict, dataclass, field
from typing import Any

from .evidence import Evidence


@dataclass(frozen=True, slots=True)
class ValidationConstraint:
    """A validation rule extracted from source annotations or declarations."""

    name: str
    value: Any = None
    message: str | None = None
    groups: tuple[str, ...] = ()
    evidence: tuple[Evidence, ...] = ()

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("constraint name must not be empty")


@dataclass(frozen=True, slots=True)
class TypeReference:
    """A language-neutral reference to a named, generic, array, or unresolved type."""

    name: str
    kind: str = "named"
    arguments: tuple["TypeReference", ...] = ()
    component_type: "TypeReference | None" = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("type reference name must not be empty")
        if self.kind not in {"named", "parameterized", "array", "type_variable", "wildcard", "unknown"}:
            raise ValueError("unsupported type reference kind")
        if self.kind == "array" and self.component_type is None:
            raise ValueError("array type references require component_type")


@dataclass(frozen=True, slots=True)
class SchemaAnnotation:
    """An annotation/decorator attribute preserved without assuming its semantics."""

    name: str
    attributes: dict[str, Any] = field(default_factory=dict)
    target: str | None = None
    evidence: tuple[Evidence, ...] = ()

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("annotation name must not be empty")


@dataclass(frozen=True, slots=True)
class SchemaDiagnostic:
    """A source-backed or unresolved schema interpretation issue."""

    code: str
    message: str
    subject: str | None = None
    severity: str = "warning"
    evidence: tuple[Evidence, ...] = ()

    def __post_init__(self) -> None:
        if not self.code.strip() or not self.message.strip():
            raise ValueError("diagnostic code and message must not be empty")
        if self.severity not in {"info", "warning", "error"}:
            raise ValueError("diagnostic severity must be info, warning, or error")


@dataclass(frozen=True, slots=True)
class FieldSchema:
    """A declared or projected field in an API-facing object schema."""

    name: str
    data_type: str
    required: bool | None = None
    nullable: bool | None = None
    description: str | None = None
    format: str | None = None
    default: Any = None
    read_only: bool = False
    write_only: bool = False
    constraints: tuple[ValidationConstraint, ...] = ()
    evidence: tuple[Evidence, ...] = ()
    declaring_schema_ref: str | None = None
    type_ref: TypeReference | None = None
    json_input: bool | None = None
    json_output: bool | None = None
    json_inclusion: str | None = None
    annotations: tuple[SchemaAnnotation, ...] = ()
    diagnostics: tuple[SchemaDiagnostic, ...] = ()

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("field name must not be empty")
        if not self.data_type.strip():
            raise ValueError("field data_type must not be empty")
        if self.read_only and self.write_only:
            raise ValueError("a field cannot be both read_only and write_only")
        if self.read_only and self.json_input is True:
            raise ValueError("read_only fields cannot be explicitly visible in JSON input")
        if self.write_only and self.json_output is True:
            raise ValueError("write_only fields cannot be explicitly visible in JSON output")


@dataclass(frozen=True, slots=True)
class ObjectSchema:
    """Reusable object definition; parent references preserve source inheritance."""

    name: str
    fields: tuple[FieldSchema, ...] = ()
    parent_schema_refs: tuple[str, ...] = ()
    description: str | None = None
    additional_properties: bool | None = None
    evidence: tuple[Evidence, ...] = ()
    annotations: tuple[SchemaAnnotation, ...] = ()
    diagnostics: tuple[SchemaDiagnostic, ...] = ()

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("schema name must not be empty")
        names = [item.name for item in self.fields]
        if len(names) != len(set(names)):
            raise ValueError("field names must be unique within an object schema")

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation of this schema."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ObjectSchema":
        """Build a schema from its JSON-decoded dictionary representation."""

        def evidence_items(items: list[dict[str, Any]] | tuple[dict[str, Any], ...]) -> tuple[Evidence, ...]:
            return tuple(item if isinstance(item, Evidence) else Evidence(**item) for item in items)

        def annotation(item: dict[str, Any]) -> SchemaAnnotation:
            return SchemaAnnotation(
                **{**item, "evidence": evidence_items(item.get("evidence", ()))}
            )

        def diagnostic(item: dict[str, Any]) -> SchemaDiagnostic:
            return SchemaDiagnostic(
                **{**item, "evidence": evidence_items(item.get("evidence", ()))}
            )

        def type_reference(item: dict[str, Any] | None) -> TypeReference | None:
            if item is None or isinstance(item, TypeReference):
                return item
            return TypeReference(
                name=item["name"],
                kind=item.get("kind", "named"),
                arguments=tuple(type_reference(arg) for arg in item.get("arguments", ())),
                component_type=type_reference(item.get("component_type")),
            )

        fields = []
        for item in data.get("fields", ()):
            constraints = tuple(
                ValidationConstraint(
                    **{
                        **constraint,
                        "groups": tuple(constraint.get("groups", ())),
                        "evidence": evidence_items(constraint.get("evidence", ())),
                    }
                )
                for constraint in item.get("constraints", ())
            )
            fields.append(
                FieldSchema(
                    **{
                        **item,
                        "constraints": constraints,
                        "evidence": evidence_items(item.get("evidence", ())),
                        "type_ref": type_reference(item.get("type_ref")),
                        "annotations": tuple(annotation(value) for value in item.get("annotations", ())),
                        "diagnostics": tuple(diagnostic(value) for value in item.get("diagnostics", ())),
                    }
                )
            )
        return cls(
            **{
                **data,
                "fields": tuple(fields),
                "parent_schema_refs": tuple(data.get("parent_schema_refs", ())),
                "evidence": evidence_items(data.get("evidence", ())),
                "annotations": tuple(annotation(value) for value in data.get("annotations", ())),
                "diagnostics": tuple(diagnostic(value) for value in data.get("diagnostics", ())),
            }
        )

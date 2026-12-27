"""Technology-neutral request/response schema models for API assets."""

from dataclasses import dataclass, field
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
class FieldSchema:
    """A field in an API-facing object schema."""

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

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("field name must not be empty")
        if not self.data_type.strip():
            raise ValueError("field data_type must not be empty")
        if self.read_only and self.write_only:
            raise ValueError("a field cannot be both read_only and write_only")


@dataclass(frozen=True, slots=True)
class ObjectSchema:
    """Reusable object definition; parent references preserve source inheritance."""

    name: str
    fields: tuple[FieldSchema, ...] = ()
    parent_schema_refs: tuple[str, ...] = ()
    description: str | None = None
    additional_properties: bool | None = None
    evidence: tuple[Evidence, ...] = ()

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("schema name must not be empty")
        names = [item.name for item in self.fields]
        if len(names) != len(set(names)):
            raise ValueError("field names must be unique within an object schema")

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation of this schema."""
        from dataclasses import asdict

        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ObjectSchema":
        """Build a schema from its JSON-decoded dictionary representation."""
        def evidence_items(items: list[dict[str, Any]]) -> tuple[Evidence, ...]:
            return tuple(Evidence(**item) for item in items)

        fields = []
        for item in data.get("fields", []):
            constraints = tuple(
                ValidationConstraint(
                    **{
                        **constraint,
                        "evidence": evidence_items(constraint.get("evidence", [])),
                    }
                )
                for constraint in item.get("constraints", [])
            )
            fields.append(
                FieldSchema(
                    **{
                        **item,
                        "constraints": constraints,
                        "evidence": evidence_items(item.get("evidence", [])),
                    }
                )
            )
        return cls(
            **{
                **data,
                "fields": tuple(fields),
                "parent_schema_refs": tuple(data.get("parent_schema_refs", ())),
                "evidence": evidence_items(data.get("evidence", [])),
            }
        )

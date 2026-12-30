from dataclasses import asdict
import json

import pytest

from api_discovery.models import (
    ApiAsset,
    ApiEndpoint,
    ApiOperation,
    ApiSource,
    DeprecationInfo,
    Evidence,
    FieldSchema,
    ObjectSchema,
    SchemaAnnotation,
    SchemaDiagnostic,
    TypeReference,
    ValidationConstraint,
)


def test_object_schema_round_trips_through_json_compatible_dict():
    evidence = Evidence("java", "SysUser.java", "getter_annotation", line_start=12)
    schema = ObjectSchema(
        name="SysUser",
        fields=(
            FieldSchema(
                name="userName",
                data_type="string",
                required=True,
                constraints=(
                    ValidationConstraint("NotBlank", evidence=(evidence,)),
                    ValidationConstraint("Size", groups=("Default", "Create"), evidence=(evidence,)),
                ),
                evidence=(evidence,),
            ),
        ),
        parent_schema_refs=("BaseEntity",),
        evidence=(evidence,),
    )
    restored = ObjectSchema.from_dict(json.loads(json.dumps(schema.to_dict())))
    assert restored == schema
    assert restored.to_dict() == asdict(schema)


def test_schema_preserves_declaring_type_generic_types_and_array_types():
    evidence = Evidence("java", "SysUser.java", "field_declaration", line_start=20)
    role_type = TypeReference("List", kind="parameterized", arguments=(TypeReference("SysRole"),))
    id_array = TypeReference(
        "Long[]", kind="array", component_type=TypeReference("Long")
    )
    schema = ObjectSchema(
        name="SysUser",
        fields=(
            FieldSchema("roles", "list", declaring_schema_ref="SysUser", type_ref=role_type, evidence=(evidence,)),
            FieldSchema("roleIds", "array", declaring_schema_ref="SysUser", type_ref=id_array),
        ),
    )
    restored = ObjectSchema.from_dict(json.loads(json.dumps(schema.to_dict())))
    assert restored == schema
    assert restored.fields[0].type_ref.arguments[0].name == "SysRole"
    assert restored.fields[1].type_ref.component_type.name == "Long"


def test_schema_preserves_json_input_output_and_conditional_inclusion_independently():
    schema = ObjectSchema(
        name="Account",
        fields=(
            FieldSchema("password", "string", json_input=True, json_output=False, write_only=True),
            FieldSchema("searchValue", "string", json_input=False, json_output=False),
            FieldSchema("params", "object", json_inclusion="non_empty"),
            FieldSchema("unknown", "string", json_input=None, json_output=None),
        ),
    )
    restored = ObjectSchema.from_dict(schema.to_dict())
    assert restored == schema
    assert restored.fields[0].json_input is True
    assert restored.fields[0].json_output is False
    assert restored.fields[2].json_inclusion == "non_empty"
    assert restored.fields[3].json_input is None


def test_schema_preserves_raw_annotation_attributes_and_evidence():
    evidence = Evidence("java", "SysUser.java", "annotation", line_start=22)
    annotation = SchemaAnnotation(
        "JsonFormat",
        attributes={"pattern": "yyyy-MM-dd HH:mm:ss"},
        target="field",
        evidence=(evidence,),
    )
    schema = ObjectSchema(name="SysUser", fields=(FieldSchema("loginDate", "date", annotations=(annotation,)),))
    assert ObjectSchema.from_dict(schema.to_dict()) == schema


def test_schema_diagnostics_preserve_unresolved_semantics():
    diagnostic = SchemaDiagnostic(
        code="unresolved_type",
        message="Could not resolve external type",
        subject="ExternalPayload",
        severity="warning",
    )
    schema = ObjectSchema(
        name="Request",
        fields=(FieldSchema("payload", "unknown", diagnostics=(diagnostic,)),),
    )
    assert ObjectSchema.from_dict(schema.to_dict()) == schema


def test_type_reference_rejects_array_without_component_type():
    with pytest.raises(ValueError, match="component_type"):
        TypeReference("String[]", kind="array")


def test_schema_diagnostic_rejects_unknown_severity():
    with pytest.raises(ValueError, match="severity"):
        SchemaDiagnostic("unknown", "Unknown issue", severity="fatal")


def test_object_schema_rejects_duplicate_field_names():
    with pytest.raises(ValueError, match="unique"):
        ObjectSchema(
            name="Duplicate",
            fields=(FieldSchema("id", "long"), FieldSchema("id", "string")),
        )


def test_field_schema_rejects_conflicting_json_access_modes():
    with pytest.raises(ValueError, match="both"):
        FieldSchema("secret", "string", read_only=True, write_only=True)


def test_api_asset_defaults_to_active_lifecycle():
    asset = ApiAsset(
        api_id="demo:GET:/health",
        project_id="demo",
        endpoint=ApiEndpoint("/health", ("GET",)),
        operation=ApiOperation("health"),
        source=ApiSource("java", "spring-mvc", "java-spring-mvc"),
    )
    assert asset.lifecycle_status == "active"
    assert asset.deprecation is None


def test_api_asset_accepts_source_backed_deprecation():
    evidence = Evidence("java", "HealthController.java", "deprecated_annotation")
    asset = ApiAsset(
        api_id="demo:GET:/old",
        project_id="demo",
        endpoint=ApiEndpoint("/old", ("GET",)),
        operation=ApiOperation("old"),
        source=ApiSource("java", "spring-mvc", "java-spring-mvc"),
        lifecycle_status="deprecated",
        deprecation=DeprecationInfo(reason="Replaced by /new", evidence=(evidence,)),
    )
    assert asset.lifecycle_status == "deprecated"
    assert asset.deprecation.evidence == (evidence,)


def test_api_asset_rejects_unknown_lifecycle_status():
    with pytest.raises(ValueError, match="lifecycle_status"):
        ApiAsset(
            api_id="demo:GET:/health",
            project_id="demo",
            endpoint=ApiEndpoint("/health", ("GET",)),
            operation=ApiOperation("health"),
            source=ApiSource("java", "spring-mvc", "java-spring-mvc"),
            lifecycle_status="removed",
        )


def test_active_api_cannot_carry_deprecation_details():
    with pytest.raises(ValueError, match="active APIs"):
        ApiAsset(
            api_id="demo:GET:/health",
            project_id="demo",
            endpoint=ApiEndpoint("/health", ("GET",)),
            operation=ApiOperation("health"),
            source=ApiSource("java", "spring-mvc", "java-spring-mvc"),
            deprecation=DeprecationInfo(reason="Legacy"),
        )

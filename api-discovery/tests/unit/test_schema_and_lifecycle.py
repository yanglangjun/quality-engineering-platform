from dataclasses import asdict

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
                constraints=(ValidationConstraint("NotBlank", evidence=(evidence,)),),
                evidence=(evidence,),
            ),
        ),
        parent_schema_refs=("BaseEntity",),
        evidence=(evidence,),
    )

    restored = ObjectSchema.from_dict(schema.to_dict())

    assert restored == schema
    assert restored.to_dict() == asdict(schema)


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

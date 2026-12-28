from datetime import datetime, timezone
import json

import pytest

from api_discovery.diff.engine import QualityDiffEngine
from api_discovery.models import (ApiAsset, ApiEndpoint, ApiOperation, ApiSource, Evidence,
    FieldSchema, ObjectSchema, SchemaDiagnostic, SchemaRelationship, TypeReference, ValidationConstraint)
from api_discovery.models.relationships import EffectiveObjectSchema
from api_discovery.versioning.json_repository import JsonQualityAssetRepository
from api_discovery.versioning.models import ProjectRevision
from api_discovery.versioning.snapshot_builder import AssetIdentityCollisionError, QualityAssetSnapshotBuilder


def _revision(value="a" * 40):
    return ProjectRevision("demo", value, branch="main", captured_at=datetime(2026, 1, 1, tzinfo=timezone.utc))


def _snapshot(tmp_path, *, revision="a" * 40, field_type="String", evidence_line=3, fields_reversed=False):
    evidence = (Evidence("java", "src/User.java", "tree-sitter", evidence_line, evidence_line,
                         "User.name", "private String name;"),)
    fields = [
        FieldSchema("name", field_type, required=True,
                    constraints=(ValidationConstraint("NotBlank", evidence=evidence),), evidence=evidence),
        FieldSchema("age", "Integer", evidence=evidence),
    ]
    if fields_reversed:
        fields.reverse()
    schema = ObjectSchema("demo.User", tuple(fields), evidence=evidence)
    api = ApiAsset("api-user", "demo", ApiEndpoint("/users", ("GET",)),
                   ApiOperation("getUser", "UserController"), ApiSource("java", "spring-mvc", "scanner"),
                   evidence=evidence)
    effective = (EffectiveObjectSchema("demo.User", tuple(fields)),)
    relations = (SchemaRelationship("api-user", "demo.User", "api_response", evidence),)
    return QualityAssetSnapshotBuilder().build(_revision(revision), apis=(api,), schemas=(schema,),
        effective_schemas=effective, relationships=relations)


def test_snapshot_fingerprint_ignores_evidence_lines_and_field_order():
    first = _snapshot(None, evidence_line=3)
    second = _snapshot(None, evidence_line=90, fields_reversed=True)
    assert first.content_fingerprint == second.content_fingerprint
    assert first.snapshot_id == second.snapshot_id


def test_snapshot_rejects_api_identity_collision():
    api1 = ApiAsset("one", "demo", ApiEndpoint("/users", ("GET",)), ApiOperation("a"), ApiSource("java", "mvc", "x"))
    api2 = ApiAsset("two", "demo", ApiEndpoint("/users", ("GET",)), ApiOperation("b"), ApiSource("java", "mvc", "x"))
    with pytest.raises(AssetIdentityCollisionError):
        QualityAssetSnapshotBuilder().build(_revision(), apis=(api1, api2), schemas=(),
            effective_schemas=(), relationships=())


def test_json_repository_round_trip_and_idempotent_save(tmp_path):
    snapshot = _snapshot(tmp_path)
    repository = JsonQualityAssetRepository(tmp_path / "assets")
    repository.save_snapshot(snapshot)
    repository.save_snapshot(snapshot)
    loaded = repository.load_snapshot(snapshot.snapshot_id)
    assert loaded.content_fingerprint == snapshot.content_fingerprint
    assert loaded.schemas == snapshot.schemas
    assert loaded.apis == snapshot.apis
    assert loaded.effective_schemas == snapshot.effective_schemas
    assert loaded.relationships == snapshot.relationships
    assert repository.list_snapshots("demo") == (snapshot.snapshot_id,)


def test_diff_detects_field_type_change_with_before_and_after_evidence(tmp_path):
    base = _snapshot(tmp_path, revision="a" * 40, field_type="String", evidence_line=3)
    head = _snapshot(tmp_path, revision="b" * 40, field_type="Long", evidence_line=8)
    diff = QualityDiffEngine().compare(base, head)
    change = next(item for item in diff.changes if item.asset_key == "field:demo:demo.User:name")
    assert change.change_type == "modified"
    assert change.before_evidence[0].line_start == 3
    assert change.after_evidence[0].line_start == 8
    assert any(item.path.endswith("/data_type") for item in change.details)


def test_evidence_only_change_does_not_create_diff(tmp_path):
    base = _snapshot(tmp_path, evidence_line=3)
    head = _snapshot(tmp_path, revision="b" * 40, evidence_line=40)
    assert QualityDiffEngine().compare(base, head).changes == ()


def test_dto_change_impacts_linked_api_through_relationship_graph(tmp_path):
    base = _snapshot(tmp_path, field_type="String")
    head = _snapshot(tmp_path, revision="b" * 40, field_type="Long")
    diff = QualityDiffEngine().compare(base, head)
    impacted = {item.asset_key for item in diff.impacts if not item.direct}
    assert "api:demo:GET:/users" in impacted


def test_field_identity_is_scoped_by_schema_and_snapshot_round_trip_preserves_constraints(tmp_path):
    snapshot = _snapshot(tmp_path)
    repository = JsonQualityAssetRepository(tmp_path / "assets")
    repository.save_snapshot(snapshot)
    loaded = repository.load_snapshot(snapshot.snapshot_id)
    field = next(item for item in loaded.schemas[0].fields if item.name == "name")
    assert field.constraints[0].name == "NotBlank"
    assert field.evidence[0].location == "src/User.java"


def test_explicit_trailing_slash_is_a_distinct_api_identity():
    plain = ApiAsset("plain", "demo", ApiEndpoint("/users", ("GET",)), ApiOperation("a"), ApiSource("java", "mvc", "x"))
    trailing = ApiAsset("trailing", "demo", ApiEndpoint("/users/", ("GET",)), ApiOperation("b"), ApiSource("java", "mvc", "x"))
    snapshot = QualityAssetSnapshotBuilder().build(_revision(), apis=(plain, trailing), schemas=(),
        effective_schemas=(), relationships=())
    assert len([key for key in snapshot.asset_fingerprints if key.startswith("api:")]) == 2


def test_diff_json_can_be_saved_and_loaded_as_structured_payload(tmp_path):
    base = _snapshot(tmp_path, field_type="String")
    head = _snapshot(tmp_path, revision="b" * 40, field_type="Long")
    diff = QualityDiffEngine().compare(base, head)
    repository = JsonQualityAssetRepository(tmp_path / "assets")
    repository.save_diff(diff)
    payload = repository.load_diff_payload(diff.diff_id)
    restored = repository.load_diff(diff.diff_id)
    assert payload["diff_id"] == diff.diff_id
    assert payload["changes"]
    assert payload["impacts"]
    assert restored.diff_id == diff.diff_id
    assert restored.changes == diff.changes
    assert restored.impacts == diff.impacts


def test_relationship_identity_keeps_distinct_field_edges():
    first = SchemaRelationship("demo.User", "demo.Role", "field_type",
        (Evidence("java", "User.java", "tree-sitter", 3, 3, "User.primaryRole"),))
    second = SchemaRelationship("demo.User", "demo.Role", "field_type",
        (Evidence("java", "User.java", "tree-sitter", 4, 4, "User.backupRole"),))
    snapshot = QualityAssetSnapshotBuilder().build(_revision(), apis=(),
        schemas=(ObjectSchema("demo.User"), ObjectSchema("demo.Role")),
        effective_schemas=(), relationships=(first, second))
    relationship_keys = [key for key in snapshot.asset_fingerprints if key.startswith("relationship:")]
    assert len(relationship_keys) == 2


def test_api_contract_change_is_reported_as_modified():
    base_api = ApiAsset("old-id", "demo", ApiEndpoint("/users", ("GET",)),
        ApiOperation("getUsers"), ApiSource("java", "spring-mvc", "scanner"))
    head_api = ApiAsset("new-id", "demo", ApiEndpoint("/users", ("GET",)),
        ApiOperation("listUsers"), ApiSource("java", "spring-mvc", "scanner"))
    builder = QualityAssetSnapshotBuilder()
    base = builder.build(_revision(), apis=(base_api,), schemas=(), effective_schemas=(), relationships=())
    head = builder.build(_revision("b" * 40), apis=(head_api,), schemas=(), effective_schemas=(), relationships=())
    diff = QualityDiffEngine().compare(base, head)
    change = next(item for item in diff.changes if item.asset_type == "api")
    assert change.change_type == "modified"
    assert any(item.path.endswith("/operation/name") for item in change.details)


def test_validation_and_jackson_contract_changes_are_detected():
    before_field = FieldSchema("createdAt", "String", required=False, json_output=True,
        format="date", constraints=(ValidationConstraint("NotNull"),))
    after_field = FieldSchema("createdAt", "String", required=True, json_output=False,
        format="date-time", constraints=(ValidationConstraint("NotBlank"),))
    builder = QualityAssetSnapshotBuilder()
    before_schema = ObjectSchema("demo.Event", (before_field,))
    after_schema = ObjectSchema("demo.Event", (after_field,))
    before = builder.build(_revision(), apis=(), schemas=(before_schema,),
        effective_schemas=(EffectiveObjectSchema("demo.Event", (before_field,)),), relationships=())
    after = builder.build(_revision("b" * 40), apis=(), schemas=(after_schema,),
        effective_schemas=(EffectiveObjectSchema("demo.Event", (after_field,)),), relationships=())
    diff = QualityDiffEngine().compare(before, after)
    change = next(item for item in diff.changes if item.asset_key == "field:demo:demo.Event:createdAt")
    paths = {item.path for item in change.details}
    assert any(path.endswith("/required") for path in paths)
    assert any(path.endswith("/format") for path in paths)
    assert any(path.endswith("/json_output") for path in paths)
    assert any(path.endswith("/constraints") for path in paths)


def test_base_field_change_impacts_inherited_dto_and_its_api():
    builder = QualityAssetSnapshotBuilder()
    api = ApiAsset("api-user", "demo", ApiEndpoint("/users", ("GET",)),
        ApiOperation("getUser"), ApiSource("java", "mvc", "scanner"))
    base_before = ObjectSchema("demo.Base", (FieldSchema("createdAt", "String"),))
    base_after = ObjectSchema("demo.Base", (FieldSchema("createdAt", "Long"),))
    user = ObjectSchema("demo.User", parent_schema_refs=("demo.Base",))
    api_rel = SchemaRelationship("api-user", "demo.User", "api_response")
    inheritance = SchemaRelationship("demo.User", "demo.Base", "inherits")
    before = builder.build(_revision(), apis=(api,), schemas=(base_before, user),
        effective_schemas=(EffectiveObjectSchema("demo.Base", base_before.fields),
                           EffectiveObjectSchema("demo.User", base_before.fields)),
        relationships=(api_rel, inheritance))
    after = builder.build(_revision("b" * 40), apis=(api,), schemas=(base_after, user),
        effective_schemas=(EffectiveObjectSchema("demo.Base", base_after.fields),
                           EffectiveObjectSchema("demo.User", base_after.fields)),
        relationships=(api_rel, inheritance))
    diff = QualityDiffEngine().compare(before, after)
    indirect = {item.asset_key for item in diff.impacts if not item.direct}
    assert "schema:demo:demo.User" in indirect
    assert "api:demo:GET:/users" in indirect



def test_snapshot_loader_rejects_tampered_asset_payload(tmp_path):
    snapshot = _snapshot(tmp_path)
    repository = JsonQualityAssetRepository(tmp_path / "assets")
    directory = repository.save_snapshot(snapshot)
    payload_path = directory / "schemas.json"
    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    payload[0]["description"] = "TAMPERED"
    payload_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="payload integrity"):
        repository.load_snapshot(snapshot.snapshot_id)


def test_diff_detects_effective_schema_diagnostic_changes():
    builder = QualityAssetSnapshotBuilder()
    schema = ObjectSchema("demo.Child")
    before_view = EffectiveObjectSchema("demo.Child", ())
    after_view = EffectiveObjectSchema("demo.Child", (), (
        SchemaDiagnostic("PARENT_SCHEMA_NOT_FOUND", "Missing parent", "demo.Parent"),
    ))
    before = builder.build(_revision(), apis=(), schemas=(schema,),
        effective_schemas=(before_view,), relationships=())
    after = builder.build(_revision("b" * 40), apis=(), schemas=(schema,),
        effective_schemas=(after_view,), relationships=())
    diff = QualityDiffEngine().compare(before, after)
    assert any(item.asset_key == "effective:demo:demo.Child" for item in diff.changes)


def test_unresolved_relationship_does_not_create_phantom_impact_nodes():
    builder = QualityAssetSnapshotBuilder()
    before_field = FieldSchema("role", "Role")
    after_field = FieldSchema("role", "String")
    before_schema = ObjectSchema("demo.User", (before_field,))
    after_schema = ObjectSchema("demo.User", (after_field,))
    unresolved = SchemaRelationship("demo.User", "Role", "unresolved_type")
    before = builder.build(_revision(), apis=(), schemas=(before_schema,),
        effective_schemas=(), relationships=(unresolved,))
    after = builder.build(_revision("b" * 40), apis=(), schemas=(after_schema,),
        effective_schemas=(), relationships=(unresolved,))
    diff = QualityDiffEngine().compare(before, after)
    assert not any("demo:Role" in item.asset_key or "demo:Role" in item.path
                   for item in diff.impacts)

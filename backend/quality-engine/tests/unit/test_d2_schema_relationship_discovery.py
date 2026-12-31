from pathlib import Path

from api_discovery.discovery.d2_discovery import JavaSchemaRelationshipDiscovery
from api_discovery.models import (
    ApiAsset, ApiEndpoint, ApiOperation, ApiSource, FieldSchema, ObjectSchema,
    TypeReference,
)


def test_effective_projection_preserves_declaring_schema_and_child_override():
    base = ObjectSchema("demo.Base", fields=(
        FieldSchema("id", "Long", declaring_schema_ref="demo.Base"),
        FieldSchema("createdAt", "Date", declaring_schema_ref="demo.Base"),
    ))
    child = ObjectSchema("demo.User", fields=(
        FieldSchema("name", "String", declaring_schema_ref="demo.User"),
        FieldSchema("id", "String", declaring_schema_ref="demo.User"),
    ), parent_schema_refs=("demo.Base",))

    effective = JavaSchemaRelationshipDiscovery().project_inheritance((base, child))
    fields = {field.name: field for field in effective["demo.User"].fields}

    assert set(fields) == {"id", "createdAt", "name"}
    assert fields["createdAt"].declaring_schema_ref == "demo.Base"
    assert fields["id"].data_type == "String"
    assert fields["id"].declaring_schema_ref == "demo.User"
    assert len(child.fields) == 2  # source declaration is not mutated


def test_field_relationships_resolve_nested_collection_map_and_array():
    role = ObjectSchema("demo.Role")
    user = ObjectSchema("demo.User", fields=(
        FieldSchema("roles", "List<Role>", type_ref=TypeReference(
            "List", "parameterized", (TypeReference("Role"),))),
        FieldSchema("attributes", "Map<String, Role>", type_ref=TypeReference(
            "Map", "parameterized", (TypeReference("String"), TypeReference("Role")))),
        FieldSchema("backup", "Role[]", type_ref=TypeReference(
            "Role[]", "array", component_type=TypeReference("Role"))),
    ))
    _, relations = JavaSchemaRelationshipDiscovery().discover(Path("."), (role, user), ())
    assert {(item.relation, item.target_ref) for item in relations} == {
        ("collection_item", "demo.Role"),
        ("map_value", "demo.Role"),
        ("field_type", "demo.Role"),
    }


def test_api_request_and_wrapped_response_are_linked_with_evidence(tmp_path):
    (tmp_path / "UserController.java").write_text("""
package demo.web;
import org.springframework.web.bind.annotation.*;
import demo.dto.UserRequest;
import demo.dto.UserView;
import com.ruoyi.common.core.domain.AjaxResult;

@RestController
class UserController {
    @PostMapping("/users")
    public AjaxResult<UserView> create(@RequestBody UserRequest request) { return null; }
}
""", encoding="utf-8")
    request = ObjectSchema("demo.dto.UserRequest")
    response = ObjectSchema("demo.dto.UserView")
    api = ApiAsset(
        api_id="api-create-user", project_id="demo",
        endpoint=ApiEndpoint("/users", ("POST",)),
        operation=ApiOperation("create", controller="UserController"),
        source=ApiSource("java", "spring-mvc", "java-spring-mvc"),
    )

    _, relations = JavaSchemaRelationshipDiscovery().discover(tmp_path, (request, response), (api,))
    found = {(item.relation, item.target_ref) for item in relations}
    assert ("api_request", "demo.dto.UserRequest") in found
    assert ("api_response", "demo.dto.UserView") in found
    assert all(item.evidence and item.evidence[0].location == "UserController.java"
               for item in relations)


def test_ambiguous_and_unresolved_field_types_emit_diagnostics_without_guessing():
    left = ObjectSchema("one.Role")
    right = ObjectSchema("two.Role")
    holder = ObjectSchema("demo.Holder", fields=(
        FieldSchema("role", "Role", type_ref=TypeReference("Role")),
        FieldSchema("missing", "MissingDto", type_ref=TypeReference("MissingDto")),
    ))

    _, relations = JavaSchemaRelationshipDiscovery().discover(Path("."), (left, right, holder), ())
    diagnostics = [item for item in relations if item.relation == "unresolved_type"]
    assert {(item.diagnostics[0].code, item.target_ref) for item in diagnostics} == {
        ("AMBIGUOUS_TYPE", "Role"),
        ("UNRESOLVED_TYPE", "MissingDto"),
    }
    assert not any(item.source_ref == "demo.Holder" and item.target_ref in {"one.Role", "two.Role"}
                   for item in relations)


def test_api_parameter_and_response_type_diagnostics_are_source_backed(tmp_path):
    (tmp_path / "UserController.java").write_text("""
package demo.web;
import org.springframework.web.bind.annotation.*;
@RestController
class UserController {
    @PostMapping("/users")
    public MissingView create(@RequestBody MissingRequest request) { return null; }
}
""", encoding="utf-8")
    api = ApiAsset(
        api_id="api-create-user", project_id="demo",
        endpoint=ApiEndpoint("/users", ("POST",)),
        operation=ApiOperation("create", controller="UserController"),
        source=ApiSource("java", "spring-mvc", "java-spring-mvc"),
    )

    _, relations = JavaSchemaRelationshipDiscovery().discover(tmp_path, (), (api,))
    diagnostics = [item for item in relations if item.relation == "unresolved_type"]
    assert {item.diagnostics[0].code for item in diagnostics} == {"UNRESOLVED_TYPE"}
    assert {item.target_ref for item in diagnostics} == {"MissingRequest", "MissingView"}
    assert all(item.evidence and item.evidence[0].location == "UserController.java"
               for item in diagnostics)


def test_field_type_resolution_prefers_declaring_package_for_duplicate_simple_names():
    local = ObjectSchema("demo.one.Role")
    foreign = ObjectSchema("demo.two.Role")
    holder = ObjectSchema("demo.one.Holder", fields=(
        FieldSchema("role", "Role", type_ref=TypeReference("Role")),
    ))
    _, relations = JavaSchemaRelationshipDiscovery().discover(Path("."), (local, foreign, holder), ())
    assert ("field_type", "demo.one.Role") in {(item.relation, item.target_ref) for item in relations}
    assert not any(item.relation == "unresolved_type" for item in relations)


def test_raw_java_collection_field_types_do_not_emit_unresolved_diagnostics():
    holder = ObjectSchema("demo.Holder", fields=(
        FieldSchema("items", "List", type_ref=TypeReference("List")),
        FieldSchema("values", "Map", type_ref=TypeReference("Map")),
        FieldSchema("roles", "Set", type_ref=TypeReference("Set")),
    ))
    _, relations = JavaSchemaRelationshipDiscovery().discover(Path("."), (holder,), ())
    assert not any(item.relation == "unresolved_type" for item in relations)


def test_relationship_discovery_includes_sources_when_project_root_is_named_build(tmp_path):
    root = tmp_path / "build"
    root.mkdir()
    (root / "BuildController.java").write_text("""
package demo.web;
import org.springframework.web.bind.annotation.*;
import demo.dto.UserRequest;
@RestController
class BuildController {
    @PostMapping("/users")
    public String create(@RequestBody UserRequest request) { return "ok"; }
}
""", encoding="utf-8")
    request = ObjectSchema("demo.dto.UserRequest")
    api = ApiAsset(
        api_id="api-build-root", project_id="demo",
        endpoint=ApiEndpoint("/users", ("POST",)),
        operation=ApiOperation("create", controller="BuildController"),
        source=ApiSource("java", "spring-mvc", "java-spring-mvc"),
    )
    _, relations = JavaSchemaRelationshipDiscovery().discover(root, (request,), (api,))
    assert ("api_request", "demo.dto.UserRequest") in {
        (item.relation, item.target_ref) for item in relations
    }

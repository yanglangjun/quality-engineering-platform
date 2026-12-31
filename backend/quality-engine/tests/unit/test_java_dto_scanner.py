from pathlib import Path

from api_discovery.adapters.java import JavaDtoScanner

BASE = """
package demo.domain;
import com.fasterxml.jackson.annotation.JsonIgnore;
import com.fasterxml.jackson.annotation.JsonFormat;
import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.constraints.*;

class BaseEntity {
    @JsonIgnore
    private String searchValue;
    @JsonFormat(pattern = "yyyy-MM-dd HH:mm:ss")
    private Date createTime;
    private String remark;
}

class SysUser extends BaseEntity {
    private Long userId;
    private String userName;
    private String password;
    private Date loginDate;
    private List<SysRole> roles;
    private Long[] roleIds;
    @JsonInclude(JsonInclude.Include.NON_EMPTY)
    private Map<String, Object> params;

    @NotBlank
    @Size(min = 0, max = 30)
    public String getUserName() { return userName; }

    @JsonProperty(access = JsonProperty.Access.WRITE_ONLY)
    public String getPassword() { return password; }
}
"""


def write_source(tmp_path: Path) -> Path:
    path = tmp_path / "SysUser.java"
    path.write_text(BASE)
    return path


def test_scanner_discovers_declared_fields_and_parent_reference(tmp_path):
    path = write_source(tmp_path)
    schemas = JavaDtoScanner().scan_file(path, tmp_path)
    by_name = {schema.name: schema for schema in schemas}
    user = by_name["demo.domain.SysUser"]
    base = by_name["demo.domain.BaseEntity"]

    assert len(user.fields) == 7
    assert len(base.fields) == 3
    assert user.parent_schema_refs == ("demo.domain.BaseEntity",)
    assert all(field.declaring_schema_ref == user.name for field in user.fields)
    assert {field.name for field in user.fields}.isdisjoint({field.name for field in base.fields})


def test_scanner_extracts_getter_validation_and_json_direction(tmp_path):
    schemas = JavaDtoScanner().scan_file(write_source(tmp_path), tmp_path)
    user = next(schema for schema in schemas if schema.name.endswith(".SysUser"))
    fields = {field.name: field for field in user.fields}

    assert {constraint.name for constraint in fields["userName"].constraints} == {"NotBlank", "Size"}
    size = next(item for item in fields["userName"].constraints if item.name == "Size")
    assert size.value == {"min": 0, "max": 30}
    assert all(item.evidence[0].extraction_method == "tree_sitter_java_getter_annotation"
               for item in fields["userName"].constraints)
    assert fields["password"].json_input is True
    assert fields["password"].json_output is False
    assert fields["password"].write_only is True


def test_scanner_preserves_field_level_jackson_metadata_and_generic_types(tmp_path):
    schemas = JavaDtoScanner().scan_file(write_source(tmp_path), tmp_path)
    by_name = {schema.name.rsplit(".", 1)[-1]: schema for schema in schemas}
    base = {field.name: field for field in by_name["BaseEntity"].fields}
    user = {field.name: field for field in by_name["SysUser"].fields}

    assert base["searchValue"].json_input is False
    assert base["searchValue"].json_output is False
    assert base["createTime"].format == "yyyy-MM-dd HH:mm:ss"
    assert user["params"].json_inclusion.endswith("NON_EMPTY")
    assert user["roles"].type_ref.kind == "parameterized"
    assert user["roles"].type_ref.arguments[0].name == "SysRole"
    assert user["roleIds"].type_ref.kind == "array"
    assert user["roleIds"].type_ref.component_type.name == "Long"


def test_scanner_evidence_is_source_relative_and_deterministic(tmp_path):
    path = write_source(tmp_path)
    scanner = JavaDtoScanner()
    first = scanner.scan_file(path, tmp_path)
    second = scanner.scan_file(path, tmp_path)

    assert first == second
    user = next(schema for schema in first if schema.name.endswith(".SysUser"))
    field = next(item for item in user.fields if item.name == "userName")
    assert field.evidence[0].location == "SysUser.java"
    assert field.evidence[0].line_start is not None
    assert field.evidence[0].symbol == "demo.domain.SysUser.userName"


def test_scanner_preserves_unicode_annotation_strings_and_getter_json_format(tmp_path):
    source = """
package demo.domain;
import com.fasterxml.jackson.annotation.JsonFormat;
import jakarta.validation.constraints.NotBlank;

class GetterFormatDto {
    private String title;
    private Date effectiveDate;

    @NotBlank(message = "标题不能为空")
    public String getTitle() { return title; }

    @JsonFormat(pattern = "yyyy/MM/dd")
    public Date getEffectiveDate() { return effectiveDate; }
}
"""
    path = tmp_path / "GetterFormatDto.java"
    path.write_text(source, encoding="utf-8")
    schema = JavaDtoScanner().scan_file(path, tmp_path)[0]
    fields = {field.name: field for field in schema.fields}

    assert fields["title"].constraints[0].message == "标题不能为空"
    assert fields["effectiveDate"].format == "yyyy/MM/dd"



def test_scanner_decodes_java_annotation_string_escapes_without_overdecoding(tmp_path):
    source = r"""
package demo.domain;
import jakarta.validation.constraints.NotBlank;

class EscapedStringsDto {
    @NotBlank(message = "标题不能为空")
    private String plain;
    @NotBlank(message = "\u4e2d\u6587")
    private String unicode;
    @NotBlank(message = "a\nb")
    private String newline;
    @NotBlank(message = "a\tb")
    private String tab;
    @NotBlank(message = "a\"b")
    private String quote;
    @NotBlank(message = "\\u0041")
    private String escapedUnicodeLiteral;
}
"""
    path = tmp_path / "EscapedStringsDto.java"
    path.write_text(source, encoding="utf-8")
    schema = JavaDtoScanner().scan_file(path, tmp_path)[0]
    messages = {field.name: field.constraints[0].message for field in schema.fields}

    assert messages["plain"] == "标题不能为空"
    assert messages["unicode"] == "中文"
    assert messages["newline"] == "a\nb"
    assert messages["tab"] == "a\tb"
    assert messages["quote"] == 'a"b'
    assert messages["escapedUnicodeLiteral"] == r"\u0041"


def test_discover_includes_dto_when_project_root_is_named_build(tmp_path):
    root = tmp_path / "build"
    root.mkdir()
    (root / "BuildDto.java").write_text("""
package demo;
class BuildDto {
    private String value;
}
""", encoding="utf-8")
    schemas = JavaDtoScanner().discover(
        __import__("api_discovery.models", fromlist=["ProjectDescriptor"]).ProjectDescriptor(
            "demo", "demo", root, language="java", framework="spring-boot"
        )
    )
    assert any(schema.name == "demo.BuildDto" for schema in schemas)

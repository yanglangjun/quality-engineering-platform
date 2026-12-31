from pathlib import Path

from api_discovery.adapters.java import JavaParser, JavaSpringMvcControllerScanner
from api_discovery.models import ProjectDescriptor

SOURCE = b'''
package demo;
import org.springframework.web.bind.annotation.*;
import org.springframework.security.access.prepost.PreAuthorize;

@RestController
@RequestMapping("/system/user")
class SysUserController {
    @GetMapping({"/", "/{userId}"})
    @PreAuthorize("@ss.hasPermi('system:user:query')")
    public Object getInfo() { return null; }

    @PostMapping("/export")
    @PreAuthorize("@ss.hasPermi('system:user:export')")
    public Object exportUsers() { return null; }

    /** @deprecated use getInfo */
    @Deprecated
    @DeleteMapping("/{userId}")
    public void remove() {}
}
'''


def make_project(path: Path) -> ProjectDescriptor:
    return ProjectDescriptor("demo", "demo", path, language="java", framework="spring-boot")


def test_parser_builds_java_syntax_tree():
    assert JavaParser().parse_bytes(SOURCE).root.type == "program"


def test_scanner_expands_routes_extracts_permissions_and_deprecation(tmp_path):
    path = tmp_path / "SysUserController.java"
    path.write_bytes(SOURCE)
    assets = JavaSpringMvcControllerScanner().scan_file(make_project(tmp_path), path)
    assert len(assets) == 4
    by_key = {(a.endpoint.http_methods[0], a.endpoint.path): a for a in assets}
    assert ("GET", "/system/user/") in by_key
    assert ("GET", "/system/user/{userId}") in by_key
    assert ("POST", "/system/user/export") in by_key
    assert ("DELETE", "/system/user/{userId}") in by_key
    assert by_key[("GET", "/system/user/")].security.permissions == ("system:user:query",)
    assert by_key[("DELETE", "/system/user/{userId}")].lifecycle_status == "deprecated"


def test_scanner_supports_java_spring_only(tmp_path):
    scanner = JavaSpringMvcControllerScanner()
    assert scanner.supports(make_project(tmp_path))
    assert not scanner.supports(ProjectDescriptor("x", "x", tmp_path, language="python", framework="fastapi"))


def test_discovery_ignores_non_controller_classes(tmp_path):
    (tmp_path / "Service.java").write_text("class Service { public void run() {} }")
    assert JavaSpringMvcControllerScanner().discover(make_project(tmp_path)) == []


def test_join_path_preserves_explicit_trailing_slash():
    from api_discovery.adapters.java.controller_scanner import _join_path

    assert _join_path("/system/user", "/") == "/system/user/"
    assert _join_path("/system/user/", "/") == "/system/user/"
    assert _join_path("/system/user", "/list") == "/system/user/list"


def test_discover_includes_controller_when_project_root_is_named_build(tmp_path):
    root = tmp_path / "build"
    root.mkdir()
    (root / "BuildController.java").write_text("""
package demo;
import org.springframework.web.bind.annotation.*;
@RestController
class BuildController {
    @GetMapping("/health")
    public String health() { return "ok"; }
}
""", encoding="utf-8")
    assets = JavaSpringMvcControllerScanner().discover(make_project(root))
    assert len(assets) == 1
    assert assets[0].endpoint.path == "/health"

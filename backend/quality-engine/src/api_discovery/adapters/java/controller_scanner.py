"""Spring MVC Controller discovery using Java AST nodes."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from tree_sitter import Node

from api_discovery.models import ApiAsset, ApiEndpoint, ApiOperation, ApiSource, DeprecationInfo, Evidence, SecurityInfo
from api_discovery.models.project import ProjectDescriptor
from .parser import JavaParser, JavaSource, annotation_nodes, descendants

_MAPPING_METHODS = {
    "GetMapping": ("GET",), "PostMapping": ("POST",), "PutMapping": ("PUT",),
    "DeleteMapping": ("DELETE",), "PatchMapping": ("PATCH",),
}


def _simple_annotation_name(source: JavaSource, annotation: Node) -> str:
    name = annotation.child_by_field_name("name")
    if name is not None:
        return source.text(name).split(".")[-1]
    identifiers = descendants(annotation, "identifier")
    return source.text(identifiers[0]).split(".")[-1] if identifiers else ""


def _annotation_values(source: JavaSource, annotation: Node) -> list[str]:
    values = []
    for node in descendants(annotation, "string_literal"):
        raw = source.text(node)
        if len(raw) >= 2:
            values.append(raw[1:-1])
    return values


def _annotations(source: JavaSource, node: Node) -> list[Node]:
    # The Java grammar exposes modifiers as a named child, not a field.
    modifiers = next((child for child in node.named_children if child.type == "modifiers"), None)
    return annotation_nodes(modifiers) if modifiers is not None else []


def _route_info(source: JavaSource, node: Node):
    for annotation in _annotations(source, node):
        name = _simple_annotation_name(source, annotation)
        if name in _MAPPING_METHODS:
            return (_annotation_values(source, annotation) or [""], _MAPPING_METHODS[name])
        if name == "RequestMapping":
            paths = _annotation_values(source, annotation) or [""]
            match = re.search(r"RequestMethod\.(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS)", source.text(annotation))
            methods = (match.group(1),) if match else ("GET", "POST", "PUT", "DELETE", "PATCH")
            return paths, methods
    return None


def _join_path(base: str, child: str) -> str:
    base_part = base.strip("/") if base else ""
    child_part = child.strip("/") if child else ""
    parts = [part for part in (base_part, child_part) if part]
    joined = "/" + "/".join(parts)

    # Preserve an explicitly declared trailing slash in Spring MVC mappings.
    if joined != "/" and child and child.endswith("/"):
        joined += "/"
    elif joined != "/" and not child_part and base and base.endswith("/"):
        joined += "/"
    return joined


def _permission_info(source: JavaSource, node: Node) -> tuple[str, ...]:
    permissions: set[str] = set()
    for annotation in _annotations(source, node):
        if _simple_annotation_name(source, annotation) == "PreAuthorize":
            annotation_text = source.text(annotation)
            extracted = re.findall(r"""(?:hasPermi|hasAuthority|hasRole)\s*\(\s*['"]([^'"]+)['"]""", annotation_text)
            permissions.update(extracted or re.findall(r"""['"]([^'"]+)['"]""", annotation_text))
    return tuple(sorted(permissions))


def _is_deprecated(source: JavaSource, node: Node) -> bool:
    if any(_simple_annotation_name(source, item) == "Deprecated" for item in _annotations(source, node)):
        return True
    prefix = source.content[max(0, node.start_byte - 1200):node.start_byte].decode("utf-8", errors="replace")
    comments = re.findall(r"/\*\*.*?\*/", prefix, flags=re.DOTALL)
    return bool(comments and re.search(r"@deprecated\b", comments[-1]))


def _evidence(source: JavaSource, node: Node, symbol: str) -> Evidence:
    return Evidence(
        source_type="source_code", location=str(source.path), extraction_method="tree_sitter_java",
        line_start=source.line(node), line_end=node.end_point.row + 1,
        symbol=symbol, excerpt=source.text(node)[:500],
    )


class JavaSpringMvcControllerScanner:
    adapter_name = "java-spring-mvc"

    def __init__(self, parser: JavaParser | None = None) -> None:
        self._parser = parser or JavaParser()

    def supports(self, project: ProjectDescriptor) -> bool:
        return (project.language or "").lower() in {"java", "jvm"} and (project.framework or "").lower() in {
            "spring", "spring-boot", "spring boot", "spring-mvc", "spring mvc"
        }

    def discover(self, project: ProjectDescriptor) -> list[ApiAsset]:
        root = Path(project.source_path)
        if not root.is_dir():
            raise FileNotFoundError(f"Project source directory does not exist: {root}")
        assets = []
        root = root.resolve()
        for path in sorted(root.rglob("*.java")):
            try:
                relative_parts = path.resolve().relative_to(root).parts
            except (OSError, ValueError):
                continue
            if any(part in {".git", "target", "build", ".idea"} for part in relative_parts):
                continue
            assets.extend(self._scan_source(project, self._parser.parse_file(path)))
        return assets

    def scan_file(self, project: ProjectDescriptor, path: Path) -> list[ApiAsset]:
        return self._scan_source(project, self._parser.parse_file(path))

    def _scan_source(self, project: ProjectDescriptor, source: JavaSource) -> list[ApiAsset]:
        results = []
        for class_node in descendants(source.root, "class_declaration"):
            class_annotations = _annotations(source, class_node)
            if not any(_simple_annotation_name(source, a) in {"RestController", "Controller"} for a in class_annotations):
                continue
            base_info = _route_info(source, class_node)
            base_paths = base_info[0] if base_info else [""]
            class_name_node = class_node.child_by_field_name("name")
            class_name = source.text(class_name_node) if class_name_node else "UnknownController"
            class_deprecated = _is_deprecated(source, class_node)
            body = class_node.child_by_field_name("body")
            if body is None:
                continue
            for method_node in descendants(body, "method_declaration"):
                route = _route_info(source, method_node)
                if route is None:
                    continue
                method_paths, methods = route
                method_name_node = method_node.child_by_field_name("name")
                operation_name = source.text(method_name_node) if method_name_node else "unknown"
                permissions = _permission_info(source, method_node)
                deprecated = class_deprecated or _is_deprecated(source, method_node)
                for base in base_paths:
                    for method_path in method_paths:
                        path = _join_path(base, method_path)
                        identity = f"{project.project_id}:{','.join(methods)}:{path}:{class_name}:{operation_name}"
                        api_id = hashlib.sha1(identity.encode()).hexdigest()
                        evidence = _evidence(source, method_node, operation_name)
                        results.append(ApiAsset(
                            api_id=api_id, project_id=project.project_id,
                            endpoint=ApiEndpoint(path, methods),
                            operation=ApiOperation(name=operation_name, controller=class_name),
                            source=ApiSource("java", "spring-mvc", self.adapter_name, project.source_revision),
                            security=SecurityInfo(permissions=permissions, evidence=(evidence,) if permissions else ()),
                            evidence=(evidence,), confidence="high",
                            lifecycle_status="deprecated" if deprecated else "active",
                            deprecation=DeprecationInfo(evidence=(evidence,)) if deprecated else None,
                        ))
        return results

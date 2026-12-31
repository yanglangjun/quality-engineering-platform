"""Deterministic Java DTO projection and API/schema relationship discovery."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

from api_discovery.adapters.java.parser import JavaParser, JavaSource, annotation_nodes, descendants
from api_discovery.models import ApiAsset, Evidence, ObjectSchema, SchemaDiagnostic, TypeReference
from api_discovery.models.relationships import EffectiveObjectSchema, SchemaRelationship


def _mods(node):
    return next((child for child in node.named_children if child.type == "modifiers"), None)


def _ann_name(source, node):
    name = node.child_by_field_name("name")
    if name is not None:
        return source.text(name).split(".")[-1]
    found = descendants(node, "identifier", "scoped_identifier")
    return source.text(found[0]).split(".")[-1] if found else ""


def _ann_values(source, node):
    values = {}
    args = next((child for child in node.named_children if child.type == "annotation_argument_list"), None)
    if args is None:
        return values
    for pair in args.named_children:
        if pair.type == "element_value_pair":
            key, value = pair.child_by_field_name("key"), pair.child_by_field_name("value")
            if key is not None and value is not None:
                raw = source.text(value).strip()
                values[source.text(key)] = raw.strip('"') if raw.startswith('"') and raw.endswith('"') else raw
    return values


def _imports(source):
    package, imports = "", {}
    for node in source.root.named_children:
        if node.type == "package_declaration":
            package = source.text(node).removeprefix("package").removesuffix(";").strip()
        elif node.type == "import_declaration":
            name = source.text(node).removeprefix("import").removesuffix(";").strip()
            if not name.endswith(".*"):
                imports[name.rsplit(".", 1)[-1]] = name
    return package, imports


def _resolve(name, package, imports, known):
    name = re.sub(r"<.*", "", name).replace("[]", "").strip()
    if not name or name in {"void", "boolean", "byte", "short", "int", "long", "char", "float", "double"}:
        return None
    if name in known:
        return known[name]
    if name in imports and imports[name] in known:
        return imports[name]
    candidate = f"{package}.{name}" if package else name
    return candidate if candidate in known else None


def _type_nodes(source, node):
    return [n for n in node.named_children if n.type in {"type_identifier", "generic_type", "array_type", "scoped_type_identifier", "integral_type", "floating_point_type", "boolean_type", "void_type"}]


def _generic_parts(raw):
    raw = raw.strip()
    if "<" not in raw or not raw.endswith(">"):
        return raw, []
    name, body = raw.split("<", 1)
    body = body[:-1]
    parts, start, depth = [], 0, 0
    for i, char in enumerate(body):
        if char == "<": depth += 1
        elif char == ">": depth -= 1
        elif char == "," and depth == 0:
            parts.append(body[start:i].strip()); start = i + 1
    parts.append(body[start:].strip())
    return name, parts


class JavaSchemaRelationshipDiscovery:
    """Derive inheritance projections and API/DTO links from Java source ASTs."""

    WRAPPERS = {"ResponseEntity", "AjaxResult", "TableDataInfo", "Result", "ApiResponse"}

    def __init__(self, parser: JavaParser | None = None):
        self.parser = parser or JavaParser()

    def project_inheritance(self, schemas: Iterable[ObjectSchema]) -> dict[str, EffectiveObjectSchema]:
        by_ref = {item.name: item for item in schemas}
        result = {}

        def build(ref, stack):
            if ref in result:
                return result[ref]
            schema = by_ref[ref]
            diagnostics = []
            ordered = {}
            for parent_ref in schema.parent_schema_refs:
                if parent_ref in stack:
                    diagnostics.append(SchemaDiagnostic("INHERITANCE_CYCLE", f"Inheritance cycle detected at {parent_ref}", ref, "error", schema.evidence))
                    continue
                if parent_ref not in by_ref:
                    diagnostics.append(SchemaDiagnostic("PARENT_SCHEMA_NOT_FOUND", f"Parent schema {parent_ref} was not discovered", ref, "warning", schema.evidence))
                    continue
                parent = build(parent_ref, stack + (ref,))
                diagnostics.extend(parent.diagnostics)
                for field in parent.fields:
                    ordered[field.name] = field
            # Child declarations override inherited fields but retain their own declaring_schema_ref.
            for field in schema.fields:
                ordered[field.name] = field
            view = EffectiveObjectSchema(ref, tuple(ordered.values()), tuple(diagnostics))
            result[ref] = view
            return view

        for ref in sorted(by_ref):
            build(ref, ())
        return result

    def discover(self, project_root: Path, schemas: Iterable[ObjectSchema], apis: Iterable[ApiAsset]):
        schemas = tuple(schemas)
        apis = tuple(apis)
        known = {schema.name: schema.name for schema in schemas}
        by_simple = {}
        for schema in schemas:
            by_simple.setdefault(schema.name.rsplit(".", 1)[-1], []).append(schema.name)
        by_simple = {name: tuple(sorted(refs)) for name, refs in by_simple.items()}

        effective = self.project_inheritance(schemas)
        relationships = []
        for schema in schemas:
            for parent in schema.parent_schema_refs:
                relationships.append(SchemaRelationship(schema.name, parent, "inherits", schema.evidence, "high" if parent in known else "low"))
            for field in schema.fields:
                ref = field.type_ref
                if ref is None:
                    continue
                targets, issues = self._field_targets_checked(ref, by_simple, schema.name.rsplit('.', 1)[0] if '.' in schema.name else '')
                for target, relation in targets:
                    relationships.append(SchemaRelationship(schema.name, target, relation, field.evidence, "high"))
                for code, raw_type, reason in issues:
                    relationships.append(SchemaRelationship(schema.name, raw_type, "unresolved_type", field.evidence, "low",
                        (SchemaDiagnostic(code, reason, f"{schema.name}.{field.name}: {raw_type}", "warning", field.evidence),)))

        # Join APIs to the exact source declaration using scanner Evidence.
        # This naturally supports one method mapped to multiple routes and prevents
        # same-name overloads/controllers in other packages from cross-linking.
        root = Path(project_root).resolve()
        api_by_source_method = {}
        for candidate in apis:
            for item in candidate.evidence:
                try:
                    # Scanner evidence may contain a relative path rooted at the
                    # caller's working directory. Normalize both absolute and
                    # relative locations against the same resolved project root.
                    relative = Path(item.location).resolve().relative_to(root).as_posix()
                except (ValueError, OSError):
                    continue
                key = (relative, item.line_start, candidate.operation.name)
                api_by_source_method.setdefault(key, []).append(candidate)
        java_paths = []
        for path in sorted(root.rglob("*.java")):
            try:
                relative_parts = path.resolve().relative_to(root).parts
            except (OSError, ValueError):
                continue
            if any(part in {".git", "target", "build", ".idea"} for part in relative_parts):
                continue
            java_paths.append(path)
        # Legacy/manually-created ApiAssets may not carry source Evidence. Permit
        # a conservative fallback only when the controller+method declaration
        # is unique in the project; never guess across overloads or packages.
        declaration_counts = {}
        for candidate_path in java_paths:
            candidate_source = self.parser.parse_file(candidate_path)
            for candidate_class in descendants(candidate_source.root, "class_declaration"):
                class_name = candidate_class.child_by_field_name("name")
                body = candidate_class.child_by_field_name("body")
                if class_name is None or body is None:
                    continue
                for candidate_method in (n for n in body.named_children if n.type == "method_declaration"):
                    method_name = candidate_method.child_by_field_name("name")
                    if method_name is not None:
                        key = (candidate_source.text(class_name), candidate_source.text(method_name))
                        declaration_counts[key] = declaration_counts.get(key, 0) + 1

        for path in java_paths:
            source = self.parser.parse_file(path)
            package, imports = _imports(source)
            for cls in descendants(source.root, "class_declaration"):
                cname = cls.child_by_field_name("name")
                if cname is None:
                    continue
                controller = source.text(cname)
                body = cls.child_by_field_name("body")
                if body is None:
                    continue
                for method in (n for n in body.named_children if n.type == "method_declaration"):
                    mn = method.child_by_field_name("name")
                    if mn is None:
                        continue
                    relative_path = path.resolve().relative_to(root).as_posix()
                    method_name = source.text(mn)
                    candidates = api_by_source_method.get((relative_path, source.line(method), method_name), [])
                    if not candidates and declaration_counts.get((controller, method_name)) == 1:
                        candidates = [
                            api for api in apis
                            if not api.evidence and api.operation.controller == controller
                            and api.operation.name == method_name
                        ]
                    if not candidates:
                        continue
                    # Multiple route assets may legitimately point to this exact declaration.
                    # Each receives the same source-backed parameter/response relationships.
                    matched_apis = candidates
                    method_symbol = f"{controller}.{source.text(mn)}"
                    evidence = (Evidence("java", path.resolve().relative_to(root).as_posix(), "tree_sitter_java_method_signature",
                                         source.line(method), method.end_point.row + 1, method_symbol, source.text(method)[:500]),)
                    params = method.child_by_field_name("parameters")
                    if params is not None:
                        for param in (n for n in params.named_children if n.type in {"formal_parameter", "spread_parameter"}):
                            type_node = param.child_by_field_name("type")
                            if type_node is None:
                                continue
                            raw_type = source.text(type_node)
                            annotations = annotation_nodes(_mods(param)) if _mods(param) is not None else []
                            names = {_ann_name(source, a) for a in annotations}
                            target = self._resolve_nested(raw_type, package, imports, by_simple)
                            if target:
                                relation = (
                                    "api_request" if "RequestBody" in names else
                                    "api_path_parameter" if "PathVariable" in names else
                                    "api_query_parameter" if "RequestParam" in names else
                                    "api_parameter"
                                )
                                for api in matched_apis:
                                    relationships.append(SchemaRelationship(api.api_id, target, relation, evidence))
                            else:
                                issue = self._type_issue(raw_type, package, imports, by_simple)
                                if issue:
                                    code, message = issue
                                    diagnostic = SchemaDiagnostic(code, message, raw_type, "warning", evidence)
                                    for api in matched_apis:
                                        relationships.append(SchemaRelationship(api.api_id, raw_type, "unresolved_type", evidence, "low", (diagnostic,)))
                    return_node = method.child_by_field_name("type")
                    if return_node is not None:
                        raw_return = source.text(return_node)
                        target = self._resolve_nested(raw_return, package, imports, by_simple)
                        if target:
                            for api in matched_apis:
                                relationships.append(SchemaRelationship(api.api_id, target, "api_response", evidence))
                        else:
                            issue = self._type_issue(raw_return, package, imports, by_simple)
                            if issue:
                                code, message = issue
                                diagnostic = SchemaDiagnostic(code, message, raw_return, "warning", evidence)
                                for api in matched_apis:
                                    relationships.append(SchemaRelationship(api.api_id, raw_return, "unresolved_type", evidence, "low", (diagnostic,)))
        # Stable output and exact duplicate suppression.
        unique = {}
        for item in relationships:
            key = (item.source_ref, item.target_ref, item.relation, item.evidence)
            unique[key] = item
        return effective, tuple(sorted(unique.values(), key=lambda r: (r.source_ref, r.relation, r.target_ref)))

    def _resolve_nested(self, raw, package, imports, by_simple):
        """Resolve DTOs recursively through arrays and nested generic wrappers."""
        raw = raw.strip().replace("...", "[]")
        while raw.endswith("[]"):
            raw = raw[:-2].strip()
        name, args = _generic_parts(raw)
        simple = name.rsplit(".", 1)[-1].strip()
        # Resolve payload DTOs before the wrapper/container schema itself.
        if args and (simple in self.WRAPPERS or simple in {"List", "Set", "Collection", "Iterable", "Optional", "Map"}):
            candidates = args[1:2] if simple == "Map" else args
            for candidate in candidates:
                target = self._resolve_nested(candidate, package, imports, by_simple)
                if target:
                    return target
        resolved = imports.get(simple)
        all_refs = {ref for refs in by_simple.values() for ref in refs}
        if name in all_refs:
            return name
        if resolved and resolved in all_refs:
            return resolved
        local = f"{package}.{simple}" if package else simple
        if local in all_refs:
            return local
        if simple in by_simple and not args and len(by_simple[simple]) == 1:
            return by_simple[simple][0]
        if simple in by_simple and len(by_simple[simple]) > 1 and not args:
            return None
        for candidate in args:
            target = self._resolve_nested(candidate, package, imports, by_simple)
            if target:
                return target
        return None

    def _type_issue(self, raw, package, imports, by_simple):
        name = raw.strip().split("<", 1)[0].replace("[]", "").strip()
        simple = name.rsplit(".", 1)[-1]
        ignored = {"void", "boolean", "byte", "short", "int", "long", "char", "float", "double",
                   "String", "Object", "Boolean", "Byte", "Short", "Integer", "Long", "Character",
                   "Float", "Double", "Number", "Date", "BigDecimal", "BigInteger", "LocalDate",
                   "LocalDateTime", "Instant", "UUID", "MultipartFile", "List", "Set", "Collection",
                   "Iterable", "Optional", "Map", "ResponseEntity", "AjaxResult", "TableDataInfo",
                   "Result", "ApiResponse"}
        if simple in ignored:
            return None
        imported = imports.get(simple)
        if imported:
            return None if imported in {item for values in by_simple.values() for item in values} else (
                "UNRESOLVED_TYPE", f"Imported type {imported} is not a discovered DTO schema"
            )
        local = f"{package}.{simple}" if package else simple
        if local in {item for values in by_simple.values() for item in values}:
            return None
        matches = by_simple.get(simple, ())
        if len(matches) > 1:
            return "AMBIGUOUS_TYPE", f"Type {name} matches multiple DTO schemas: {', '.join(matches)}"
        if not matches:
            return "UNRESOLVED_TYPE", f"Type {name} does not match a discovered DTO schema"
        return None

    def _field_targets_checked(self, ref: TypeReference, by_simple, package=''):
        if ref.kind == "array" and ref.component_type:
            return self._field_targets_checked(ref.component_type, by_simple, package)
        targets, issues = [], []
        if ref.kind == "parameterized":
            simple = ref.name.rsplit(".", 1)[-1]
            args = ref.arguments[1:2] if simple == "Map" else ref.arguments
            relation = "map_value" if simple == "Map" else (
                "collection_item" if simple in {"List", "Set", "Collection", "Iterable", "Optional"} else "field_type"
            )
            for arg in args:
                child_targets, child_issues = self._field_targets_checked(arg, by_simple, package)
                targets.extend((target, relation) for target, _ in child_targets)
                issues.extend(child_issues)
        elif ref.kind == "named":
            simple = ref.name.rsplit(".", 1)[-1]
            all_refs = {item for values in by_simple.values() for item in values}
            local = f"{package}.{simple}" if package else simple
            if ref.name in all_refs:
                targets.append((ref.name, "field_type"))
            elif local in all_refs:
                targets.append((local, "field_type"))
            else:
                matches = by_simple.get(simple, ())
                if len(matches) == 1:
                    targets.append((matches[0], "field_type"))
                elif len(matches) > 1:
                    issues.append(("AMBIGUOUS_TYPE", ref.name, f"Type {ref.name} matches multiple DTO schemas: {', '.join(matches)}"))
                elif simple not in {"String", "Object", "Boolean", "Integer", "Long", "Double", "Float", "Short", "Byte", "Character", "Number", "Date", "BigDecimal", "BigInteger", "LocalDate", "LocalDateTime", "Instant", "UUID", "void", "boolean", "byte", "short", "int", "long", "char", "float", "double", "List", "Set", "Map", "Collection", "Iterable", "Optional"}:
                    issues.append(("UNRESOLVED_TYPE", ref.name, f"Type {ref.name} does not match a discovered DTO schema"))
        return targets, issues

    def _field_targets(self, ref: TypeReference, by_simple):
        if ref.kind == "array" and ref.component_type:
            yield from self._field_targets(ref.component_type, by_simple)
        elif ref.kind == "parameterized":
            simple = ref.name.rsplit(".", 1)[-1]
            if simple == "Map":
                args = ref.arguments[1:2]
                relation = "map_value"
            else:
                args = ref.arguments
                relation = "collection_item" if simple in {"List", "Set", "Collection", "Iterable", "Optional"} else "field_type"
            for arg in args:
                for target, _ in self._field_targets(arg, by_simple):
                    yield target, relation
        elif ref.kind in {"named", "type_variable"}:
            target = by_simple.get(ref.name.rsplit(".", 1)[-1])
            if target:
                yield target, "field_type"

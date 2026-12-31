"""Source-only Java DTO/schema discovery using Tree-sitter."""
from __future__ import annotations

import re
from pathlib import Path

from tree_sitter import Node

from api_discovery.models import (
    Evidence,
    FieldSchema,
    ObjectSchema,
    SchemaAnnotation,
    SchemaDiagnostic,
    TypeReference,
    ValidationConstraint,
)
from api_discovery.models.project import ProjectDescriptor
from .parser import JavaParser, JavaSource, annotation_nodes, descendants


_VALIDATION_ANNOTATIONS = {"NotNull", "NotEmpty", "NotBlank", "Size", "Min", "Max", "DecimalMin", "DecimalMax", "Email", "Pattern", "Positive", "PositiveOrZero", "Negative", "NegativeOrZero", "Past", "PastOrPresent", "Future", "FutureOrPresent", "Xss"}
_JACKSON_ANNOTATIONS = {"JsonProperty", "JsonIgnore", "JsonFormat", "JsonInclude", "JsonAlias", "JsonSetter", "JsonGetter"}
_EXCLUDED_SUFFIXES = ("Controller", "Service", "Mapper", "Config", "Configuration", "Application")


def _modifiers(node: Node) -> Node | None:
    return next((child for child in node.named_children if child.type == "modifiers"), None)


def _annotations(source: JavaSource, node: Node) -> list[Node]:
    modifiers = _modifiers(node)
    return annotation_nodes(modifiers) if modifiers is not None else []


def _annotation_name(source: JavaSource, node: Node) -> str:
    name = node.child_by_field_name("name")
    if name is not None:
        return source.text(name).split(".")[-1]
    identifiers = descendants(node, "identifier", "scoped_identifier")
    return source.text(identifiers[0]).split(".")[-1] if identifiers else ""


def _parse_value(raw: str):
    value = raw.strip()
    if not value:
        return None
    if value.startswith('"') and value.endswith('"'):
        # Decode Java escapes one character at a time so an escaped
        # backslash (\\) cannot activate a following \uXXXX.
        text = value[1:-1]
        escapes = {
            "b": "\b", "t": "\t", "n": "\n", "f": "\f",
            "r": "\r", '"': '"', "'": "'", "\\": "\\",
        }
        decoded = []
        index = 0
        while index < len(text):
            char = text[index]
            if char != "\\" or index + 1 >= len(text):
                decoded.append(char)
                index += 1
                continue
            escaped = text[index + 1]
            if escaped == "u":
                cursor = index + 2
                while cursor < len(text) and text[cursor] == "u":
                    cursor += 1
                digits = text[cursor:cursor + 4]
                if len(digits) == 4 and re.fullmatch(r"[0-9a-fA-F]{4}", digits):
                    decoded.append(chr(int(digits, 16)))
                    index = cursor + 4
                    continue
            if escaped in escapes:
                decoded.append(escapes[escaped])
                index += 2
                continue
            decoded.extend((char, escaped))
            index += 2
        return "".join(decoded)
    if value.startswith("'") and value.endswith("'"):
        return value[1:-1]
    if value in {"true", "false"}:
        return value == "true"
    if value == "null":
        return None
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    if re.fullmatch(r"-?(?:\d+\.\d*|\d*\.\d+)", value):
        return float(value)
    return value

def _annotation_attributes(source: JavaSource, annotation: Node) -> dict:
    args = next((n for n in annotation.named_children if n.type == "annotation_argument_list"), None)
    if args is None:
        return {}
    result = {}
    positional = []
    for child in args.named_children:
        if child.type == "element_value_pair":
            key = child.child_by_field_name("key")
            value = child.child_by_field_name("value")
            if key is not None and value is not None:
                result[source.text(key)] = _parse_value(source.text(value))
        elif child.type not in {"identifier"}:
            positional.append(_parse_value(source.text(child)))
    if positional:
        result["value"] = positional[0] if len(positional) == 1 else positional
    return result


def _evidence(source: JavaSource, node: Node, symbol: str, method: str) -> Evidence:
    return Evidence(
        source_type="java",
        location=source.path.as_posix(),
        extraction_method=method,
        line_start=source.line(node),
        line_end=node.end_point.row + 1,
        symbol=symbol,
        excerpt=source.text(node)[:500],
    )


def _split_generic_args(value: str) -> list[str]:
    parts, start, depth = [], 0, 0
    for index, char in enumerate(value):
        if char == "<":
            depth += 1
        elif char == ">":
            depth -= 1
        elif char == "," and depth == 0:
            parts.append(value[start:index].strip())
            start = index + 1
    tail = value[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _type_reference(raw: str, type_parameters: set[str] | None = None) -> TypeReference:
    value = re.sub(r"\s+", "", raw)
    type_parameters = type_parameters or set()
    if not value or value == "?":
        return TypeReference(value or "?", kind="wildcard")
    if value.endswith("[]"):
        return TypeReference(value, kind="array", component_type=_type_reference(value[:-2], type_parameters))
    if value.startswith("?extends"):
        return TypeReference(value, kind="wildcard", arguments=(_type_reference(value[len("?extends"):], type_parameters),))
    if value.startswith("?super"):
        return TypeReference(value, kind="wildcard", arguments=(_type_reference(value[len("?super"):], type_parameters),))
    if "<" in value and value.endswith(">"):
        name, args = value.split("<", 1)
        arguments = tuple(_type_reference(item, type_parameters) for item in _split_generic_args(args[:-1]))
        return TypeReference(name, kind="parameterized", arguments=arguments)
    if value in type_parameters:
        return TypeReference(value, kind="type_variable")
    if value in {"void", "boolean", "byte", "short", "int", "long", "char", "float", "double"}:
        return TypeReference(value)
    return TypeReference(value)


def _package_and_imports(source: JavaSource) -> tuple[str, dict[str, str]]:
    package = ""
    imports = {}
    for node in source.root.named_children:
        if node.type == "package_declaration":
            package = source.text(node).removeprefix("package").removesuffix(";").strip()
        elif node.type == "import_declaration":
            name = source.text(node).removeprefix("import").removesuffix(";").strip()
            name = name.removeprefix("static ").removeprefix("static")
            if not name.endswith(".*"):
                imports[name.rsplit(".", 1)[-1]] = name
    return package, imports


def _resolve_type_name(name: str, package: str, imports: dict[str, str]) -> str:
    if "." in name:
        return name
    if name in imports:
        return imports[name]
    return f"{package}.{name}" if package else name


def _getter_field(method_name: str) -> str | None:
    if method_name.startswith("get") and len(method_name) > 3:
        return method_name[3:4].lower() + method_name[4:]
    if method_name.startswith("is") and len(method_name) > 2:
        return method_name[2:3].lower() + method_name[3:]
    return None


def _class_type_parameters(source: JavaSource, node: Node) -> set[str]:
    params = next((n for n in node.named_children if n.type == "type_parameters"), None)
    return {source.text(n) for n in descendants(params, "type_parameter")} if params is not None else set()


class JavaDtoScanner:
    """Discover declared Java object schemas without compiling or executing the target."""

    adapter_name = "java-dto"

    def __init__(self, parser: JavaParser | None = None) -> None:
        self._parser = parser or JavaParser()

    def supports(self, project: ProjectDescriptor) -> bool:
        return (project.language or "").lower() in {"java", "jvm"}

    def discover(self, project: ProjectDescriptor) -> list[ObjectSchema]:
        root = Path(project.source_path)
        if not root.is_dir():
            raise FileNotFoundError(f"Project source directory does not exist: {root}")
        schemas = []
        root = root.resolve()
        for path in sorted(root.rglob("*.java")):
            try:
                relative_parts = path.resolve().relative_to(root).parts
            except (OSError, ValueError):
                continue
            if any(part in {".git", "target", "build", ".idea"} for part in relative_parts):
                continue
            schemas.extend(self._scan_source(self._parser.parse_file(path), root))
        return sorted(schemas, key=lambda item: item.name)

    def scan_file(self, path: Path, source_root: Path | None = None) -> list[ObjectSchema]:
        path = Path(path)
        return self._scan_source(self._parser.parse_file(path), Path(source_root) if source_root else path.parent)

    def _scan_source(self, source: JavaSource, source_root: Path) -> list[ObjectSchema]:
        package, imports = _package_and_imports(source)
        results = []
        for node in descendants(source.root, "class_declaration", "record_declaration"):
            name_node = node.child_by_field_name("name")
            if name_node is None:
                continue
            class_name = source.text(name_node)
            if class_name.endswith(_EXCLUDED_SUFFIXES):
                continue
            body = node.child_by_field_name("body")
            if body is None:
                continue
            type_parameters = _class_type_parameters(source, node)
            class_ref = f"{package}.{class_name}" if package else class_name
            declared_fields: list[FieldSchema] = []
            field_nodes: dict[str, Node] = {}
            for field_node in (item for item in body.named_children if item.type == "field_declaration"):
                modifiers = source.text(_modifiers(field_node)) if _modifiers(field_node) else ""
                if re.search(r"\bstatic\b", modifiers):
                    continue
                type_node = field_node.child_by_field_name("type")
                if type_node is None:
                    continue
                raw_type = source.text(type_node)
                for variable in (n for n in field_node.named_children if n.type == "variable_declarator"):
                    field_name_node = variable.child_by_field_name("name")
                    if field_name_node is None:
                        continue
                    field_name = source.text(field_name_node)
                    if field_name == "serialVersionUID":
                        continue
                    field_symbol = f"{class_ref}.{field_name}"
                    declaration_evidence = _evidence(source, field_node, field_symbol, "tree_sitter_java_field")
                    annotations = []
                    constraints = []
                    diagnostics = []
                    for annotation_node in _annotations(source, field_node):
                        annotation_name = _annotation_name(source, annotation_node)
                        annotation_evidence = _evidence(source, annotation_node, field_symbol, "tree_sitter_java_field_annotation")
                        attributes = _annotation_attributes(source, annotation_node)
                        annotations.append(SchemaAnnotation(annotation_name, attributes, "field", (annotation_evidence,)))
                        if annotation_name in _VALIDATION_ANNOTATIONS:
                            constraints.append(ValidationConstraint(
                                annotation_name, value=attributes.get("value", attributes or None),
                                message=attributes.get("message"),
                                groups=tuple(attributes.get("groups", ())) if isinstance(attributes.get("groups", ()), (list, tuple)) else (),
                                evidence=(annotation_evidence,),
                            ))
                    json_input = json_output = None
                    json_inclusion = field_format = None
                    read_only = write_only = False
                    for annotation_node in _annotations(source, field_node):
                        annotation_name = _annotation_name(source, annotation_node)
                        attributes = _annotation_attributes(source, annotation_node)
                        if annotation_name == "JsonProperty":
                            access = str(attributes.get("access", ""))
                            if access.endswith("WRITE_ONLY"):
                                json_input, json_output, write_only = True, False, True
                            elif access.endswith("READ_ONLY"):
                                json_input, json_output, read_only = False, True, True
                        elif annotation_name == "JsonIgnore":
                            ignored = attributes.get("value", True)
                            json_input = json_output = not bool(ignored)
                        elif annotation_name == "JsonFormat":
                            field_format = attributes.get("pattern")
                        elif annotation_name == "JsonInclude":
                            json_inclusion = str(attributes.get("value", ""))
                    required = any(item.name in {"NotNull", "NotBlank", "NotEmpty"} for item in constraints)
                    field = FieldSchema(
                        name=field_name,
                        data_type=raw_type,
                        required=True if required else None,
                        nullable=False if required else None,
                        declaring_schema_ref=class_ref,
                        type_ref=_type_reference(raw_type, type_parameters),
                        format=field_format,
                        read_only=read_only,
                        write_only=write_only,
                        constraints=tuple(constraints),
                        evidence=(declaration_evidence,),
                        json_input=json_input,
                        json_output=json_output,
                        json_inclusion=json_inclusion,
                        annotations=tuple(annotations),
                        diagnostics=tuple(diagnostics),
                    )
                    declared_fields.append(field)
                    field_nodes[field_name] = field_node

            # Getter annotations augment the same declared field without changing its declaration evidence.
            for method_node in (item for item in body.named_children if item.type == "method_declaration"):
                method_name_node = method_node.child_by_field_name("name")
                if method_name_node is None:
                    continue
                method_name = source.text(method_name_node)
                field_name = _getter_field(method_name)
                params = method_node.child_by_field_name("parameters")
                if field_name not in field_nodes or (params is not None and any(n.type == "formal_parameter" for n in params.named_children)):
                    continue
                index = next(i for i, field in enumerate(declared_fields) if field.name == field_name)
                field = declared_fields[index]
                annotations = list(field.annotations)
                constraints = list(field.constraints)
                diagnostics = list(field.diagnostics)
                for annotation_node in _annotations(source, method_node):
                    annotation_name = _annotation_name(source, annotation_node)
                    annotation_evidence = _evidence(source, annotation_node, f"{class_ref}.{method_name}", "tree_sitter_java_getter_annotation")
                    attributes = _annotation_attributes(source, annotation_node)
                    annotations.append(SchemaAnnotation(annotation_name, attributes, "getter", (annotation_evidence,)))
                    if annotation_name in _VALIDATION_ANNOTATIONS:
                        constraints.append(ValidationConstraint(
                            annotation_name, value=attributes.get("value", attributes or None),
                            message=attributes.get("message"),
                            groups=tuple(attributes.get("groups", ())) if isinstance(attributes.get("groups", ()), (list, tuple)) else (),
                            evidence=(annotation_evidence,),
                        ))
                json_input, json_output, inclusion = field.json_input, field.json_output, field.json_inclusion
                field_format = field.format
                read_only, write_only = field.read_only, field.write_only
                for annotation_node in _annotations(source, method_node):
                    annotation_name = _annotation_name(source, annotation_node)
                    attrs = _annotation_attributes(source, annotation_node)
                    if annotation_name == "JsonProperty":
                        access = str(attrs.get("access", ""))
                        if access.endswith("WRITE_ONLY"):
                            json_input, json_output, write_only = True, False, True
                        elif access.endswith("READ_ONLY"):
                            json_input, json_output, read_only = False, True, True
                    elif annotation_name == "JsonIgnore":
                        ignored = attrs.get("value", True)
                        json_input = json_output = not bool(ignored)
                    elif annotation_name == "JsonInclude":
                        inclusion = str(attrs.get("value", ""))
                    elif annotation_name == "JsonFormat":
                        field_format = attrs.get("pattern")
                required = field.required is True or any(
                    item.name in {"NotNull", "NotBlank", "NotEmpty"} for item in constraints
                )
                declared_fields[index] = FieldSchema(
                    name=field.name, data_type=field.data_type,
                    required=True if required else field.required,
                    nullable=False if required else field.nullable,
                    description=field.description, format=field_format, default=field.default,
                    read_only=read_only, write_only=write_only, constraints=tuple(constraints),
                    evidence=field.evidence, declaring_schema_ref=field.declaring_schema_ref, type_ref=field.type_ref,
                    json_input=json_input, json_output=json_output, json_inclusion=inclusion,
                    annotations=tuple(annotations), diagnostics=tuple(diagnostics),
                )

            parent_refs = []
            superclass = node.child_by_field_name("superclass")
            if superclass is not None:
                type_nodes = [n for n in superclass.named_children if n.type in {"type_identifier", "generic_type", "scoped_type_identifier"}]
                if type_nodes:
                    raw_parent = source.text(type_nodes[-1])
                    parent_name = re.split(r"[<.]", raw_parent)[0]
                    if parent_name not in {"Object", "Record"}:
                        parent_refs.append(_resolve_type_name(parent_name, package, imports))

            class_annotations = []
            class_evidence = _evidence(source, node, class_ref, "tree_sitter_java_class")
            for annotation_node in _annotations(source, node):
                annotation_name = _annotation_name(source, annotation_node)
                class_annotations.append(SchemaAnnotation(
                    annotation_name, _annotation_attributes(source, annotation_node), "type",
                    (_evidence(source, annotation_node, class_ref, "tree_sitter_java_class_annotation"),),
                ))
            if not declared_fields and not parent_refs:
                continue
            try:
                relative = source.path.relative_to(source_root).as_posix()
            except ValueError:
                relative = source.path.as_posix()
            # Keep evidence repository-relative when the source root is known.
            class_evidence = Evidence(
                class_evidence.source_type, relative, class_evidence.extraction_method,
                class_evidence.line_start, class_evidence.line_end, class_evidence.symbol, class_evidence.excerpt,
            )
            normalized_fields = []
            for field in declared_fields:
                field_evidence = tuple(Evidence(
                    e.source_type, relative, e.extraction_method, e.line_start, e.line_end, e.symbol, e.excerpt
                ) for e in field.evidence)
                normalized_fields.append(FieldSchema(
                    name=field.name, data_type=field.data_type, required=field.required, nullable=field.nullable,
                    description=field.description, format=field.format, default=field.default,
                    read_only=field.read_only, write_only=field.write_only, constraints=tuple(
                        ValidationConstraint(c.name, c.value, c.message, c.groups, tuple(Evidence(
                            e.source_type, relative, e.extraction_method, e.line_start, e.line_end, e.symbol, e.excerpt
                        ) for e in c.evidence)) for c in field.constraints
                    ), evidence=field_evidence, declaring_schema_ref=field.declaring_schema_ref,
                    type_ref=field.type_ref, json_input=field.json_input, json_output=field.json_output,
                    json_inclusion=field.json_inclusion, annotations=tuple(SchemaAnnotation(
                        a.name, a.attributes, a.target, tuple(Evidence(
                            e.source_type, relative, e.extraction_method, e.line_start, e.line_end, e.symbol, e.excerpt
                        ) for e in a.evidence)
                    ) for a in field.annotations), diagnostics=field.diagnostics,
                ))
            normalized_class_annotations = tuple(SchemaAnnotation(
                item.name, item.attributes, item.target, tuple(Evidence(
                    e.source_type, relative, e.extraction_method, e.line_start, e.line_end, e.symbol, e.excerpt
                ) for e in item.evidence)
            ) for item in class_annotations)
            results.append(ObjectSchema(
                name=class_ref, fields=tuple(normalized_fields), parent_schema_refs=tuple(parent_refs),
                evidence=(class_evidence,), annotations=normalized_class_annotations,
            ))
        return results

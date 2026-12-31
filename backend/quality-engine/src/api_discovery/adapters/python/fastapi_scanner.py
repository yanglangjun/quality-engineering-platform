"""Source-only FastAPI and Pydantic discovery adapters.

The scanner parses Python syntax with the standard-library AST. It never imports
or executes target project modules.
"""
from __future__ import annotations

import ast
import hashlib
import re
import tokenize
from pathlib import Path
from typing import Iterable

from api_discovery.models import (
    ApiAsset, ApiEndpoint, ApiOperation, ApiParameter, ApiSource, Evidence,
    FieldSchema, ObjectSchema, SchemaAnnotation, SchemaDiagnostic,
    SecurityInfo, TypeReference, ValidationConstraint,
)
from api_discovery.models.project import ProjectDescriptor
from api_discovery.models.relationships import EffectiveObjectSchema, SchemaRelationship


_EXCLUDED = {".git", ".venv", "venv", "env", ".env", "virtualenv", "__pycache__", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".nox", "build", "dist", "site-packages"}
_SCALARS = {
    "str", "int", "float", "bool", "bytes", "None", "NoneType", "Any",
    "dict", "Dict", "list", "List", "tuple", "Tuple", "set", "Set",
    "frozenset", "Sequence", "Mapping", "Iterable", "Iterator",
    "Literal", "datetime", "date", "time", "timedelta", "UUID", "Decimal",
    "Path", "EmailStr", "IPvAnyAddress", "IPvAnyNetwork", "SecretStr",
}
_CONSTRAINTS = {"gt", "ge", "lt", "le", "multiple_of", "min_length", "max_length", "pattern", "regex", "min_items", "max_items"}
_PARAM_HELPERS = {"Path": "path", "Query": "query", "Header": "header", "Cookie": "cookie", "Body": "body", "Form": "body", "File": "body", "Depends": "dependency", "Security": "dependency"}


def _walk(node: ast.AST):
    yield node
    for child in ast.iter_child_nodes(node):
        yield from _walk(child)


def _unparse(node: ast.AST | None) -> str | None:
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:
        return None


def _literal(node: ast.AST | None):
    if node is None:
        return None
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError):
        return _unparse(node)


def _annotation_name(node: ast.AST | None) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return _annotation_name(node.value)
    return ""


def _call_keywords(node: ast.Call) -> dict[str, ast.AST]:
    return {item.arg: item.value for item in node.keywords if item.arg}


def _evidence(path: Path, source: str, node: ast.AST, symbol: str, method: str) -> Evidence:
    lines = source.splitlines()
    start = getattr(node, "lineno", 1)
    end = getattr(node, "end_lineno", start)
    excerpt = "\n".join(lines[max(0, start - 1):min(len(lines), end)])[:500]
    return Evidence(
        source_type="python", location=path.as_posix(), extraction_method=method,
        line_start=start, line_end=end, symbol=symbol, excerpt=excerpt,
    )


def _type_ref(node: ast.AST | None) -> TypeReference | None:
    if node is None:
        return None
    if isinstance(node, ast.Subscript) and _annotation_name(node.value) == "Annotated":
        args = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        return _type_ref(args[0]) if args else None
    if isinstance(node, ast.Constant) and node.value is None:
        return TypeReference("None")
    if isinstance(node, ast.Name):
        return TypeReference(node.id, kind="named" if node.id not in {"Any", "TypeVar"} else "unknown")
    if isinstance(node, ast.Attribute):
        return TypeReference(_unparse(node) or node.attr)
    if isinstance(node, ast.Subscript):
        name = _unparse(node.value) or "unknown"
        raw_args = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        args = tuple(item for item in (_type_ref(arg) for arg in raw_args) if item is not None)
        return TypeReference(name, kind="parameterized", arguments=args)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        args = tuple(item for item in (_type_ref(node.left), _type_ref(node.right)) if item is not None)
        return TypeReference("Union", kind="parameterized", arguments=args)
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return TypeReference(node.value)
    return TypeReference(_unparse(node) or "unknown", kind="unknown")


def _simple_type(ref: TypeReference | None) -> str:
    if ref is None:
        return "unknown"
    if ref.kind == "parameterized":
        return ref.name + "[" + ", ".join(_simple_type(arg) for arg in ref.arguments) + "]"
    return ref.name


def _contains_model_type(ref: TypeReference | None) -> bool:
    if ref is None:
        return False
    name = ref.name.rsplit(".", 1)[-1]
    if name in {"Annotated", "Optional", "Union", "UnionType"}:
        return any(_contains_model_type(item) for item in ref.arguments)
    if name in {"Literal"} or name in _SCALARS:
        return False
    if ref.kind == "parameterized":
        return any(_contains_model_type(item) for item in ref.arguments)
    return True


def _contains_none(ref: TypeReference | None) -> bool:
    if ref is None:
        return False
    name = ref.name.rsplit(".", 1)[-1]
    if name in {"None", "NoneType", "Optional"}:
        return True
    return any(_contains_none(item) for item in ref.arguments)


def _is_required_sentinel(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is Ellipsis


def _required_from_helper(default: ast.AST | None) -> bool:
    if default is None:
        return True
    if isinstance(default, ast.Call):
        keywords = _call_keywords(default)
        sentinel = keywords.get("default")
        if sentinel is None and default.args:
            sentinel = default.args[0]
        if sentinel is None:
            return True
        return _is_required_sentinel(sentinel)
    return False


def _field_default(default: ast.AST | None):
    if default is None:
        return None, True
    if isinstance(default, ast.Call) and _annotation_name(default.func) == "Field":
        keywords = _call_keywords(default)
        if "default_factory" in keywords:
            return None, False
        value = keywords.get("default")
        if value is None and default.args:
            value = default.args[0]
        if value is None:
            return None, True
        if _is_required_sentinel(value):
            return None, True
        return _literal(value), False
    if _is_required_sentinel(default):
        return None, True
    if isinstance(default, ast.Call):
        return None, False
    return _literal(default), False


def _module_name(root: Path, path: Path) -> str:
    relative = path.resolve().relative_to(root.resolve()).with_suffix("")
    parts = list(relative.parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts) or path.stem


def _python_files(root: Path):
    root = root.resolve()
    for path in sorted(root.rglob("*.py")):
        try:
            relative_parts = path.resolve().relative_to(root).parts
        except (OSError, ValueError):
            continue
        if any(part.casefold() in _EXCLUDED for part in relative_parts):
            continue
        yield path


def _parse(path: Path):
    try:
        with tokenize.open(path) as stream:
            source = stream.read()
        return source, ast.parse(source, filename=str(path))
    except (OSError, UnicodeError, SyntaxError, ValueError, LookupError):
        return "", None


def _decorator_call(node: ast.AST) -> tuple[str, ast.Call | None]:
    if isinstance(node, ast.Call):
        return _annotation_name(node.func), node
    if isinstance(node, ast.Attribute):
        return node.attr, None
    return _annotation_name(node), None


def _route_path(node: ast.Call | None) -> str | None:
    if node is None or not node.args:
        return None
    value = _literal(node.args[0])
    return value if isinstance(value, str) else None


def _join_path(*parts: str) -> str:
    values = [part.strip("/") for part in parts if part and part.strip("/")]
    return "/" + "/".join(values) if values else "/"


def _router_prefixes(tree: ast.Module) -> dict[str, str]:
    prefixes: dict[str, str] = {}
    include_prefixes: dict[str, str] = {}
    for node in _walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            value = node.value
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if isinstance(value, ast.Call) and _annotation_name(value.func) == "APIRouter":
                prefix = _literal(_call_keywords(value).get("prefix")) or ""
                for target in targets:
                    if isinstance(target, ast.Name):
                        prefixes[target.id] = prefix
        if isinstance(node, ast.Call) and _annotation_name(node.func) == "include_router" and node.args:
            router = node.args[0]
            if isinstance(router, ast.Name):
                prefix = _literal(_call_keywords(node).get("prefix")) or ""
                include_prefixes[router.id] = prefix
    return {name: _join_path(include_prefixes.get(name, ""), prefix) for name, prefix in prefixes.items()}


def _decorator_routes(function: ast.FunctionDef | ast.AsyncFunctionDef, prefixes: dict[str, str]):
    for decorator in function.decorator_list:
        name, call = _decorator_call(decorator)
        if call is None:
            continue
        if name.lower() in {"get", "post", "put", "patch", "delete", "options", "head"}:
            path = _route_path(call)
            methods = [name.upper()]
        elif name == "api_route":
            path = _route_path(call)
            methods_node = _call_keywords(call).get("methods")
            methods = _literal(methods_node) or ["GET"]
        else:
            continue
        if not path:
            continue
        receiver = decorator.func.value.id if isinstance(decorator.func, ast.Attribute) and isinstance(decorator.func.value, ast.Name) else ""
        yield _join_path(prefixes.get(receiver, ""), path), tuple(str(item).upper() for item in methods)


class PythonFastApiScanner:
    """Discover FastAPI route declarations without importing the application."""

    adapter_name = "python-fastapi"

    def supports(self, project: ProjectDescriptor) -> bool:
        return (project.language or "").casefold() == "python" and (project.framework or "").casefold().replace("_", "-") == "fastapi"

    def discover(self, project: ProjectDescriptor) -> list[ApiAsset]:
        root = Path(project.source_path)
        if not root.is_dir():
            raise FileNotFoundError(f"Project source directory does not exist: {root}")
        assets: list[ApiAsset] = []
        for path in _python_files(root):
            source, tree = _parse(path)
            if tree is None:
                continue
            prefixes = _router_prefixes(tree)
            module = _module_name(root, path)
            for function in (item for item in tree.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))):
                for route, methods in _decorator_routes(function, prefixes):
                    symbol = f"{module}.{function.name}"
                    evidence = _evidence(path, source, function, symbol, "python_ast_fastapi_route")
                    identity = f"{project.project_id}:{','.join(sorted(methods))}:{route}:{symbol}"
                    api_id = hashlib.sha1(identity.encode("utf-8")).hexdigest()
                    parameters = []
                    path_names = set(re.findall(r"{([^}:]+)(?::[^}]+)?}", route))
                    positional = list(function.args.posonlyargs) + list(function.args.args)
                    positional_defaults = [None] * (len(positional) - len(function.args.defaults)) + list(function.args.defaults)
                    args_and_defaults = list(zip(positional, positional_defaults)) + list(zip(function.args.kwonlyargs, function.args.kw_defaults))
                    for arg, default in args_and_defaults:
                        if arg.arg in {"self", "cls"}:
                            continue
                        annotation = arg.annotation
                        helper = None
                        default_helper = None
                        annotated_helper = None
                        if isinstance(default, ast.Call):
                            default_helper = _PARAM_HELPERS.get(_annotation_name(default.func))
                            helper = default_helper
                        if isinstance(annotation, ast.Subscript) and _annotation_name(annotation.value) == "Annotated":
                            metadata = annotation.slice.elts if isinstance(annotation.slice, ast.Tuple) else [annotation.slice]
                            for item in metadata[1:]:
                                if isinstance(item, ast.Call):
                                    item_helper = _PARAM_HELPERS.get(_annotation_name(item.func))
                                    if item_helper:
                                        helper = helper or item_helper
                                        annotated_helper = item
                        type_ref = _type_ref(annotation)
                        is_model = _contains_model_type(type_ref)
                        location = helper or ("path" if arg.arg in path_names else ("body" if is_model else "query"))
                        if helper:
                            if default_helper:
                                required = _required_from_helper(default)
                            elif default is not None:
                                # An explicit Python default makes the parameter optional,
                                # even when Annotated metadata contains Query() or Path().
                                required = False
                            elif annotated_helper is not None:
                                required = _required_from_helper(annotated_helper)
                            else:
                                required = True
                        else:
                            required = default is None
                        parameters.append(ApiParameter(
                            name=arg.arg, location=location,
                            required=required,
                            data_type=_simple_type(type_ref),
                        ))
                    response_node = next((
                        _call_keywords(call).get("response_model")
                        for dec in function.decorator_list
                        for _, call in [_decorator_call(dec)]
                        if call is not None and _call_keywords(call).get("response_model") is not None
                    ), function.returns)
                    response_type = _unparse(response_node)
                    assets.append(ApiAsset(
                        api_id=api_id, project_id=project.project_id,
                        endpoint=ApiEndpoint(route, methods),
                        operation=ApiOperation(name=function.name, controller=module),
                        source=ApiSource("python", "fastapi", self.adapter_name, project.source_revision),
                        security=SecurityInfo(),
                        parameters=tuple(parameters), evidence=(evidence,),
                        confidence="high",
                        metadata={"response_type": response_type} if response_type else {},
                    ))
        return sorted(assets, key=lambda item: (item.endpoint.path, item.endpoint.http_methods, item.operation.name))


class PythonPydanticSchemaScanner:
    """Discover Pydantic BaseModel declarations and source-defined fields."""

    adapter_name = "python-pydantic"

    def supports(self, project: ProjectDescriptor) -> bool:
        return (project.language or "").casefold() == "python" and (project.framework or "").casefold().replace("_", "-") == "fastapi"

    def discover(self, project: ProjectDescriptor) -> list[ObjectSchema]:
        root = Path(project.source_path)
        parsed = []
        class_index = {}
        imports_by_module = {}

        def imported_module(module: str, node: ast.ImportFrom, is_package: bool = False) -> str:
            if node.level == 0:
                return node.module or ""
            # A module represented by __init__.py is itself the package;
            # ordinary modules use their containing package.
            package = module.split(".") if is_package else module.split(".")[:-1]
            ascend = max(node.level - 1, 0)
            if ascend:
                package = package[:-ascend] if ascend <= len(package) else []
            return ".".join([*package, *(node.module.split(".") if node.module else [])])

        for path in _python_files(root):
            source, tree = _parse(path)
            if tree is None:
                continue
            module = _module_name(root, path)
            imports = {}
            for item in tree.body:
                if isinstance(item, ast.ImportFrom):
                    target_module = imported_module(module, item, path.name == "__init__.py")
                    for alias in item.names:
                        imports[alias.asname or alias.name] = f"{target_module}.{alias.name}" if target_module else alias.name
                elif isinstance(item, ast.Import):
                    for alias in item.names:
                        # Without an explicit alias, Python binds the first
                        # package segment; with an alias, it binds the full module.
                        bound_name = alias.asname or alias.name.split(".")[0]
                        imports[bound_name] = alias.name if alias.asname else alias.name.split(".")[0]
            imports_by_module[module] = imports
            classes = [item for item in tree.body if isinstance(item, ast.ClassDef)]
            parsed.append((path, source, module, classes))
            for cls in classes:
                class_index[f"{module}.{cls.name}"] = (path, source, module, cls)

        def resolve_base(module: str, base: ast.AST) -> str:
            imports = imports_by_module.get(module, {})
            target = base.value if isinstance(base, ast.Subscript) else base
            if isinstance(target, ast.Attribute):
                dotted = _unparse(target) or ""
                first, separator, remainder = dotted.partition(".")
                imported_root = imports.get(first)
                if imported_root and separator:
                    # An import such as import pkg.base_models binds pkg to
                    # the full imported module path; do not append it twice.
                    if dotted == imported_root or dotted.startswith(imported_root + "."):
                        return dotted
                    return f"{imported_root}.{remainder}"
                return dotted
            name = _annotation_name(target)
            imported = imports.get(name)
            if imported:
                return imported
            return f"{module}.{name}" if name else ""

        model_refs = set()
        for ref, (_, _, module, cls) in class_index.items():
            for base in cls.bases:
                resolved = resolve_base(module, base)
                if resolved in {"BaseModel", "pydantic.BaseModel", "pydantic.main.BaseModel"}:
                    model_refs.add(ref)
        changed = True
        while changed:
            changed = False
            for ref, (_, _, module, cls) in class_index.items():
                if ref in model_refs:
                    continue
                if any(resolve_base(module, base) in model_refs for base in cls.bases):
                    model_refs.add(ref)
                    changed = True

        schemas = []
        for path, source, module, classes in parsed:
            imports = imports_by_module[module]
            for node in classes:
                name = f"{module}.{node.name}"
                if name not in model_refs:
                    continue
                fields = []
                for member in node.body:
                    if not isinstance(member, ast.AnnAssign) or not isinstance(member.target, ast.Name):
                        continue
                    field_name = member.target.id
                    if field_name.startswith("_"):
                        continue
                    ref = _type_ref(member.annotation)
                    default = member.value
                    nullable = _contains_none(ref)
                    constraints = []
                    annotations = []
                    description = None
                    field_default, required = _field_default(default)
                    if isinstance(default, ast.Call) and _annotation_name(default.func) == "Field":
                        keywords = _call_keywords(default)
                        description = _literal(keywords.get("description"))
                        if "default_factory" in keywords:
                            annotations.append(SchemaAnnotation("default_factory", {"expression": _unparse(keywords["default_factory"])}, "field"))
                        for key in _CONSTRAINTS:
                            if key in keywords:
                                constraints.append(ValidationConstraint(key, _literal(keywords[key])))
                        aliases = {key: _literal(value) for key, value in keywords.items() if key in {"alias", "validation_alias", "serialization_alias", "title", "examples"}}
                        if aliases:
                            annotations.append(SchemaAnnotation("Field", aliases, "field"))
                    field_evidence = _evidence(path, source, member, f"{name}.{field_name}", "python_ast_pydantic_field")
                    fields.append(FieldSchema(
                        name=field_name, data_type=_simple_type(ref),
                        required=required, nullable=True if nullable else None,
                        description=description, default=field_default,
                        constraints=tuple(constraints), evidence=(field_evidence,),
                        declaring_schema_ref=name, type_ref=ref,
                        annotations=tuple(annotations),
                    ))
                parent_refs = []
                for base in node.bases:
                    resolved = resolve_base(module, base)
                    if resolved in model_refs:
                        parent_refs.append(resolved)
                class_evidence = _evidence(path, source, node, name, "python_ast_pydantic_model")
                schemas.append(ObjectSchema(
                    name=name, fields=tuple(fields), parent_schema_refs=tuple(sorted(set(parent_refs))),
                    evidence=(class_evidence,),
                ))
        return sorted(schemas, key=lambda item: item.name)


class PythonSchemaRelationshipDiscovery:
    """Build Python API/schema relationships and inherited field projections."""

    def project_inheritance(self, schemas: Iterable[ObjectSchema]):
        by_ref = {item.name: item for item in schemas}
        by_simple = {}
        for item in schemas:
            by_simple.setdefault(item.name.rsplit(".", 1)[-1], []).append(item.name)
        result = {}

        def resolve(ref: str) -> str | None:
            if ref in by_ref:
                return ref
            matches = by_simple.get(ref.rsplit(".", 1)[-1], [])
            return matches[0] if len(matches) == 1 else None

        def build(ref: str, stack: tuple[str, ...]):
            if ref in result:
                return result[ref]
            schema = by_ref[ref]
            ordered = {}
            diagnostics = []
            for parent_ref in schema.parent_schema_refs:
                target = resolve(parent_ref)
                if target is None:
                    diagnostics.append(SchemaDiagnostic("PARENT_SCHEMA_NOT_FOUND", f"Parent schema {parent_ref} was not discovered", ref, "warning", schema.evidence))
                    continue
                if target in stack:
                    diagnostics.append(SchemaDiagnostic("INHERITANCE_CYCLE", f"Inheritance cycle detected at {target}", ref, "error", schema.evidence))
                    continue
                for field in build(target, stack + (ref,)).fields:
                    ordered[field.name] = field
            for field in schema.fields:
                ordered[field.name] = field
            result[ref] = EffectiveObjectSchema(ref, tuple(ordered.values()), tuple(diagnostics))
            return result[ref]

        for ref in sorted(by_ref):
            build(ref, ())
        return result

    def discover(self, project_root: Path, schemas: Iterable[ObjectSchema], apis: Iterable[ApiAsset]):
        schemas, apis = tuple(schemas), tuple(apis)
        by_simple = {}
        for schema in schemas:
            by_simple.setdefault(schema.name.rsplit(".", 1)[-1], []).append(schema.name)
        by_simple = {key: tuple(sorted(value)) for key, value in by_simple.items()}
        known = {item.name for item in schemas}
        relationships = []

        def resolve_type(ref: TypeReference | None):
            if ref is None:
                return []
            if ref.kind == "parameterized":
                found = []
                for arg in ref.arguments:
                    found.extend(resolve_type(arg))
                return found
            simple = ref.name.rsplit(".", 1)[-1]
            if ref.name in known:
                return [ref.name]
            matches = by_simple.get(simple, ())
            return [matches[0]] if len(matches) == 1 else []

        for schema in schemas:
            for parent in schema.parent_schema_refs:
                target = parent if parent in known else (by_simple.get(parent.rsplit(".", 1)[-1], [None])[0] if len(by_simple.get(parent.rsplit(".", 1)[-1], [])) == 1 else None)
                if target:
                    relationships.append(SchemaRelationship(schema.name, target, "inherits", schema.evidence))
            for field in schema.fields:
                for target in resolve_type(field.type_ref):
                    relationships.append(SchemaRelationship(schema.name, target, "field_type", field.evidence))

        root = Path(project_root).resolve()
        for api in apis:
            evidence_item = next((item for item in api.evidence if item.location), None)
            if evidence_item is None:
                continue
            try:
                path = Path(evidence_item.location).resolve()
                path.relative_to(root)
            except (ValueError, OSError):
                continue
            source, tree = _parse(path)
            if tree is None:
                continue
            function = next((
                item for item in tree.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                and item.name == api.operation.name
                and getattr(item, "lineno", None) == evidence_item.line_start
            ), None)
            if function is None:
                continue

            parameter_metadata = {item.name: item for item in api.parameters}
            args = list(function.args.posonlyargs) + list(function.args.args) + list(function.args.kwonlyargs)
            for arg in args:
                if arg.arg in {"self", "cls"}:
                    continue
                parameter = parameter_metadata.get(arg.arg)
                location = parameter.location if parameter else "unknown"
                if location in {"dependency", "unknown"}:
                    continue
                targets = resolve_type(_type_ref(arg.annotation))
                if not targets:
                    continue
                if location == "path":
                    relation = "api_path_parameter"
                elif location == "body":
                    relation = "api_request"
                elif location == "query":
                    relation = "api_query_parameter"
                else:
                    relation = "api_parameter"
                relation_evidence = (_evidence(path, source, arg, f"{function.name}.{arg.arg}", "python_ast_fastapi_parameter"),)
                for target in targets:
                    relationships.append(SchemaRelationship(api.api_id, target, relation, relation_evidence))

            response = None
            for decorator in function.decorator_list:
                _, call = _decorator_call(decorator)
                if call is not None:
                    response = _call_keywords(call).get("response_model") or response
            response = response or function.returns
            for target in resolve_type(_type_ref(response)):
                relation_evidence = (_evidence(path, source, function, function.name, "python_ast_fastapi_response"),)
                relationships.append(SchemaRelationship(api.api_id, target, "api_response", relation_evidence))

        unique = {}
        for item in relationships:
            unique[(item.source_ref, item.target_ref, item.relation, item.evidence)] = item
        return self.project_inheritance(schemas), tuple(sorted(unique.values(), key=lambda item: (item.source_ref, item.relation, item.target_ref)))

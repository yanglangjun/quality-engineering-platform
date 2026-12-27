# API Discovery

Language-agnostic API discovery package. Framework-specific discovery logic lives in adapters; downstream components consume canonical API assets.

## Status

- Core project, asset, evidence and discovery models: implemented.
- Adapter protocol, registry, dispatcher and normalization boundary: implemented.
- Java Tree-sitter parser and initial Spring MVC Controller route scanner: implemented.
- DTO/schema scanning and endpoint-to-schema association: planned next.
- FastAPI, PHP and OpenAPI adapters: extension points only, not implemented.

## Java Spring MVC discovery

The adapter reads Java source files and extracts Controller routes from
`@RestController` / `@Controller`, class-level `@RequestMapping`, method-level
mapping annotations, `@PreAuthorize` string expressions, and deprecation markers.
It does not compile, import, build, or execute the inspected project.

    python -m pip install -e ".[dev]"
    pytest

Each discovered endpoint includes source evidence. DTO field constraints, inherited
fields, parameter binding details, and authentication semantics beyond explicit
permission annotations are not yet inferred.

# Java Spring MVC Scanner — Phase 1

## Goal

Build the first language-specific adapter while preserving the language-neutral API asset contract.

## Implemented

- Tree-sitter Java parsing without compiling or executing target projects.
- Discovery of `@RestController` and `@Controller` classes.
- Class-level and method-level Spring MVC mapping annotations.
- Expansion of multiple route values into individual API assets.
- Extraction of explicit `@PreAuthorize` string expressions as permission evidence.
- Recognition of `@Deprecated` and Javadoc `@deprecated` markers.
- Deterministic API IDs and source evidence locations.

## Known limitations

- DTO schemas and inherited fields are not scanned or associated with endpoints.
- Request parameter binding and method parameter types are not yet modeled.
- `@PreAuthorize` extraction preserves literals; it does not interpret SpEL.
- Authentication requirements remain unknown unless later evidence-backed rules are added.
- Composed/custom mapping annotations, interface-declared mappings, and complex path expressions are unsupported.
- Malformed source is parsed best-effort; parser diagnostics are not yet surfaced.
- Deprecation reason/replacement are not inferred from prose.

## Next steps

1. Add DTO type and field scanning, including inherited fields.
2. Read validation and Jackson annotations from fields and getters.
3. Associate request/response DTO schemas with API assets.
4. Add RuoYi fixture-based golden tests for route and permission counts.

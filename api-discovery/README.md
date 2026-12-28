# API and Schema Discovery

API and Schema Discovery is the source-analysis subsystem of the AI-driven software quality engineering platform. It discovers canonical, evidence-backed API and DTO/schema assets for downstream relationship analysis, revision comparison, AI-assisted quality engineering, and test design.

## Current status

Implemented:
- Technology-neutral project, API asset, discovery result, and Evidence models.
- Adapter protocol, registry, dispatcher, and normalization boundary.
- Java Tree-sitter Spring MVC Controller route scanner.
- Initial source-only Java DTO scanner for declared fields, inheritance references, validation annotations, Jackson metadata, generic/array types, and source Evidence.
- Initial API lifecycle/deprecation and DTO/schema data models.
- Unit tests and RuoYi source-fixture verification.

Planned:
- Effective inherited-field projection and API-to-schema relationship discovery (D2).
- API request/response schema relationships.
- Revisioned snapshots and asset diffs.

## Java Spring MVC discovery

The Controller adapter reads source and extracts routes from `@RestController` / `@Controller`, mapping annotations, explicit `@PreAuthorize` expressions, and deprecation markers. The `JavaDtoScanner` separately discovers declared object schemas, parent references, field/getter validation and Jackson annotations, and generic/array type references. Both scanners use Tree-sitter only; they do not compile, import, build, or execute the inspected project.

Install and test:

```bash
python -m pip install -e ".[dev]"
pytest
```

## Boundaries

This package discovers source-backed facts. It does not execute target applications, generate authoritative test outcomes, or own AI orchestration. API-to-schema relationship analysis, revision management, test assets, and platform-managed execution belong to downstream platform capabilities.

FastAPI, PHP, and OpenAPI adapters are extension points only; they are not implemented.

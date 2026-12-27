# API and Schema Discovery

API and Schema Discovery is the source-analysis subsystem of the AI-driven software quality engineering platform. It discovers canonical, evidence-backed API and DTO/schema assets for downstream relationship analysis, revision comparison, AI-assisted quality engineering, and test design.

## Current status

Implemented:
- Technology-neutral project, API asset, discovery result, and Evidence models.
- Adapter protocol, registry, dispatcher, and normalization boundary.
- Java Tree-sitter Spring MVC Controller route scanner.
- Initial API lifecycle/deprecation and DTO/schema data models.
- Unit tests and RuoYi source-fixture verification.

Planned:
- Complete Java DTO/schema scanner.
- Inherited/effective fields and validation/Jackson extraction.
- API request/response schema relationships.
- Revisioned snapshots and asset diffs.

## Java Spring MVC discovery

The current adapter reads source and extracts Controller routes from `@RestController` / `@Controller`, class-level and method-level mapping annotations, explicit `@PreAuthorize` expressions, and deprecation markers. It does not compile, import, build, or execute the inspected project.

Install and test:

```bash
python -m pip install -e ".[dev]"
pytest
```

## Boundaries

This package discovers source-backed facts. It does not execute target applications, generate authoritative test outcomes, or own AI orchestration. API-to-schema relationship analysis, revision management, test assets, and platform-managed execution belong to downstream platform capabilities.

FastAPI, PHP, and OpenAPI adapters are extension points only; they are not implemented.

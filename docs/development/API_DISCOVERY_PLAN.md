# Quality Asset Discovery Development Plan

## Goal

Build the trusted quality-asset foundation for the AI-driven software quality engineering platform. The implemented scope includes Java Spring MVC / Spring Boot and source-only Python FastAPI with Pydantic; Django, Flask, and other adapters remain future extension points.

## Baseline

The Java Spring MVC Controller scanner is implemented and has passed the RuoYi source-fixture verification baseline. The verified baseline recorded 14 endpoints for SysUserController and 147 endpoints across 24 controllers in the fixture. This is source scanning, not runtime HTTP verification.

## Work packages

### D0 — Discovery contract and API scanner (implemented baseline)
- Technology-neutral project, API asset, discovery result, and Evidence models.
- Adapter protocol, registry, dispatcher, normalization boundary.
- Java Spring MVC route, method, explicit permission, and deprecation extraction.
- Unit tests and RuoYi source-fixture comparison.

### D1 — DTO/schema scanner
- Discover DTO classes and fields.
- Resolve declared types, nested object/collection references, and parent classes.
- Extract field annotations from fields and getters where applicable.
- Extract Bean Validation constraints and groups.
- Extract Jackson read/write access, ignore/include behavior, and date formats.
- Preserve evidence and unknowns.

**Acceptance:** compare selected RuoYi DTOs, including SysUser and BaseEntity, against a manually reviewed field/constraint/serialization baseline.

**Detailed specification and first acceptance baseline:** [Java DTO Scanner Specification](JAVA_DTO_SCANNER_SPECIFICATION.md).

### D2 — Effective schema and relationship discovery
- Preserve source inheritance and compute an effective field view without losing declaration provenance.
- Resolve API method parameters, request bodies, return types, and wrapper types.
- Associate API operations with reusable request/response schema assets.
- Record relationship evidence and ambiguity warnings.

**Acceptance:** selected APIs expose correct request/response schema references and inherited fields with traceable evidence.

### Python — FastAPI and Pydantic adapter (initial implementation)\n- Parse FastAPI route decorators and Pydantic BaseModel declarations without importing or executing project code.\n- Emit the shared API, schema, evidence, and relationship models.\n- Persist and compare through the existing revision-bound snapshot pipeline.\n- Initial limits and acceptance are defined in [Python FastAPI Scanner Specification](PYTHON_FASTAPI_SCANNER_SPECIFICATION.md).\n\n### D3 — Quality asset versioning and diff analysis
- Bind API, declared DTO, effective DTO, relationship, and diagnostic assets to an immutable project revision.
- Separate stable asset identity from semantic content fingerprints; exclude source Evidence coordinates and scan timestamps from semantic fingerprints while preserving Evidence in snapshots.
- Persist immutable, deterministic snapshots through a repository abstraction; first implementation uses atomic JSON directory storage.
- Compare API contracts, DTO declarations, fields, validation constraints, Jackson behavior, inheritance projections, relationships, and diagnostics.
- Produce structured field-level changes with before/after Evidence.
- Analyze direct changes and indirect API/DTO impacts through the union of before/after relationship graphs.
- Reject ambiguous identity collisions; do not guess rename matches.

**Detailed frozen specification:** [D3 Quality Asset Versioning Specification](D3_QUALITY_ASSET_VERSIONING_SPECIFICATION.md).

**Acceptance:** same semantic assets produce deterministic fingerprints; snapshot/diff JSON round trips work; evidence-only changes and field-order changes do not create false diffs; all supported contract changes are detected; inherited changes propagate to descendant DTOs and linked APIs; RuoYi snapshots persist and compare without building or executing the target project.

## Non-goals for this plan

AI analysis, test generation, test execution, CI integration, and quality governance are downstream capabilities. They are covered by the platform roadmap and must not be pulled into the scanner as hidden responsibilities.

## Verification

- Unit tests for supported syntax and explicit unsupported cases.
- Reviewed RuoYi fixture baselines for API and DTO/schema facts.
- Evidence checks for source locations and extraction methods.
- No target source import, build, or execution.
- Unknown semantics are reported, not guessed.

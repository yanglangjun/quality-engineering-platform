# API and Schema Discovery Architecture

## Responsibility

API Discovery is the platform subsystem that converts supported project source into canonical, source-backed quality assets. It is the entry point to the quality asset layer, not the whole product.

It discovers facts; it does not execute target application code, decide release quality, or replace the verification execution subsystem.

## Principles

1. Framework and language specifics remain inside adapters.
2. Downstream services consume canonical technology-neutral models.
3. Target source is treated as untrusted, read-only input.
4. Unknown or ambiguous facts are preserved as unknown and surfaced as warnings.
5. Every extracted fact should carry evidence and confidence where practical.
6. Discovery is revision-aware; a result must be attributable to a project revision when one is available.

## Current architecture

- **Project input:** ProjectDescriptor identifies project, source location, technology hints, and optional revision.
- **Adapter contract:** ApiDiscoveryAdapter exposes adapter_name, supports(project), and discover(project).
- **Registry and dispatcher:** select a supported adapter and reject unsupported or ambiguous matches.
- **Canonical models:** API assets, endpoint/operation/security/parameter data, schema objects, fields, constraints, and Evidence.
- **Normalization:** validate adapter output before downstream persistence or serialization.

## Target discovery capabilities

### API discovery
- Controller routes, HTTP methods, operation names, and explicit permission annotations.
- Deprecation lifecycle where explicitly declared.
- Parameters and request/response binding when determinable.
- Source location, symbol, extraction method, and confidence.

### DTO/schema discovery
- Object fields and data types.
- Inherited and nested fields with source-level parent relationships preserved.
- Validation constraints, groups, and messages.
- Jackson read/write behavior, formats, defaults, and inclusion rules where determinable.
- Evidence for fields, constraints, and inheritance relationships.

### Adapter strategy

Java Spring MVC is the first implementation. Python FastAPI with Pydantic is now an additional source-only adapter using the same canonical assets and snapshot pipeline. Django, Flask, PHP frameworks, and OpenAPI document ingestion remain future adapters. OpenAPI is a source-description adapter family, not a programming-language adapter.

## Data boundaries

- API and schema definitions are reusable assets; APIs reference schemas rather than duplicating fields.
- Preserve source declarations separately from any later effective/flattened schema view.
- Do not infer authentication or permission semantics from naming conventions.
- Do not infer requiredness, nullability, or defaults when the source does not establish them.
- Keep adapter-specific metadata optional and namespaced.

## Safety

Adapters must not import or execute target application code, build scripts, or project-defined commands. Parsing is bounded. Unsupported constructs produce warnings rather than fabricated facts.

## Relationship to other subsystems

Discovery feeds the quality asset repository. Relationship analysis connects APIs to schemas. Revision comparison identifies changes. AI consumes the resulting quality context but does not replace deterministic discovery. Verification execution consumes reviewed test assets and persists actual results.

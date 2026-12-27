# Canonical Software Quality Asset Specification

## Purpose

Define technology-neutral, traceable asset concepts used by discovery, change analysis, AI-assisted engineering, test management, and verification. This document specifies the logical contract; it does not claim all objects are implemented or persisted yet.

## Project and revision identity

- **Project:** stable identity for a connected software system.
- **ProjectRevision:** immutable source revision, normally a commit SHA plus branch/tag metadata where available.
- **AssetSnapshot:** a discovery snapshot for a project revision, including adapter/schema versions and completion status.

A revision and its snapshot must be identifiable independently of mutable branch names.

## API assets

An API asset represents a logical operation and its exposed endpoint(s).

Core facts:
- Stable api_id within a project.
- Project and source revision/snapshot reference.
- Endpoint path and uppercase HTTP methods.
- Operation name/controller/summary where known.
- Parameters and explicit security/permission facts.
- Lifecycle status and source-backed deprecation details.
- Evidence and extraction confidence.

Rules:
- Paths are absolute and begin with /.
- One logical operation may expand to multiple endpoints.
- Authentication and permission requirements are distinct.
- Authentication is true, false, or unknown.
- Absence of a permission annotation is not proof that an endpoint is public unless the framework semantics establish that conclusion.
- Deprecation is distinct from HTTP DELETE or other operation semantics.

## Schema assets

- **ObjectSchema:** reusable DTO/object definition.
- **FieldSchema:** field name, declared type, required/nullable state when known, format/default, read/write behavior, constraints, and Evidence.
- **ValidationConstraint:** validation rule, value, message, groups, and Evidence.
- **SchemaReference:** relationship to parent, nested, request, or response schemas.

Preserve declared inheritance and nested references. An effective schema view may later resolve inherited fields, but it must not erase the source declaration or create duplicate field identities.

## API-to-schema relationships

Represent request and response relationships explicitly, including binding location (body, path, query, header, or framework-specific), direction, confidence, and Evidence. A DTO reused by multiple APIs remains one reusable schema asset.

## Evidence

Evidence records where a fact came from and how it was extracted:
- source type and location;
- extraction method;
- optional line range and symbol;
- optional excerpt.

Evidence supports traceability, not correctness by itself. A fact may have multiple evidence records. Avoid storing secrets or unnecessarily large source excerpts.

## Version and change model

- **AssetSnapshot:** immutable set of discovered assets for a revision.
- **AssetChange:** added, removed, or modified asset with before/after references and changed properties.
- **ImpactRelation:** explainable relationship from a changed asset to potentially affected APIs, schemas, tests, or findings.

Change analysis must be reproducible from snapshots. AI may enrich risk interpretation but cannot alter the underlying diff facts.

## Test and quality records

Test scenarios/cases, verification runs, individual executions, case results, quality reports, findings, and execution artifacts are specified in [Quality Execution Architecture](QUALITY_EXECUTION_ARCHITECTURE.md) and the roadmap. They are related quality records, not fields to embed wholesale inside API assets.

## Modeling rules

- Canonical models remain technology-neutral.
- Adapter-specific facts are optional and namespaced.
- Unknown values remain null/unknown rather than guessed.
- IDs must be stable across irrelevant source line changes.
- Every relationship should identify its provenance and revision context.
- Schema serialization must be versioned before long-term persistence is introduced.

## Implementation status

Implemented: initial API asset, endpoint, operation, security, deprecation, Evidence, and basic object/field/constraint models.

Planned: full DTO extraction, API-schema relationships, persisted revisions/snapshots, change/impact records, and durable storage.

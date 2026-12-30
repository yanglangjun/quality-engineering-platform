# Canonical Software Quality Asset Specification

## Purpose

Define technology-neutral, traceable asset concepts used by discovery, change analysis, AI-assisted engineering, test management, and verification. This document records both the logical model and the implementation boundary; it does not imply that every downstream record is exposed as a Web product feature.

## Project and revision identity

- **Project:** stable identity for a connected software system.
- **ProjectRevision:** immutable source revision, normally a commit SHA plus branch/tag metadata where available.
- **AssetSnapshot:** a discovery snapshot for a project revision, including adapter/schema versions and completion status.

The project registry currently persists project records in SQLite. Revision and quality snapshot capabilities are implemented in the versioning/quality-asset layer. A branch name is mutable and must never replace an immutable commit identity.

## API assets

An API asset represents a logical operation and its exposed endpoint(s).

Core facts include stable project-scoped identity, project/revision/snapshot reference, endpoint path and HTTP methods, operation/controller metadata, parameters, explicit security/permission facts, lifecycle/deprecation status, and source Evidence.

Rules:
- Paths are absolute and begin with /.
- One logical operation may expand to multiple endpoints.
- Authentication and permission requirements are distinct.
- Authentication is true, false, or unknown.
- Absence of a permission annotation is not proof that an endpoint is public unless framework semantics establish that conclusion.
- Deprecation is distinct from HTTP DELETE or other operation semantics.

## Schema assets

- **ObjectSchema:** reusable DTO/object definition.
- **FieldSchema:** field name, declared type, required/nullable state when known, format/default, read/write behavior, constraints, and Evidence.
- **ValidationConstraint:** validation rule, value, message, groups, and Evidence.
- **SchemaReference:** relationship to parent, nested, request, or response schemas.

The Java DTO scanner, inherited-field projection, and API/schema relationship discovery are implemented. Preserve declared inheritance and nested references; effective schema projection must not erase source declarations or create duplicate field identities.

## API-to-schema relationships

Request and response relationships include binding location (body, path, query, header, or framework-specific), direction, confidence, and Evidence. A DTO reused by multiple APIs remains one reusable schema asset. D2 relationship discovery is implemented; exact extraction limits and ambiguity behavior are defined by the Java scanner specifications.

## Evidence

Evidence records source type/location, extraction method, optional line range and symbol, and optional excerpt. Evidence supports traceability, not correctness by itself. A fact may have multiple evidence records. Avoid storing secrets or unnecessarily large source excerpts.

## Version and change model

- **AssetSnapshot:** immutable set of discovered assets for a revision.
- **AssetChange:** added, removed, or modified asset with before/after references and changed properties.
- **ImpactRelation:** explainable relationship from a changed asset to potentially affected APIs, schemas, tests, or findings.

Snapshot, structured diff, and deterministic impact capabilities are implemented. AI may enrich risk interpretation but cannot alter underlying diff facts.

## Related quality records

TestScenario/TestCase, RegressionPlan, VerificationRun, ExecutionRecord, TestCaseResult, TestReport, ArtifactRecord, QualityGateEvaluation, Finding, and RepairTask are separate related records. Their current implementation and persistence boundaries are inventoried in [Implementation Baseline](../IMPLEMENTATION_BASELINE.md) and [Storage Migration Baseline](../STORAGE_MIGRATION_BASELINE.md).

## Modeling rules

- Canonical models remain technology-neutral.
- Adapter-specific facts are optional and namespaced.
- Unknown values remain null/unknown rather than guessed.
- IDs must be stable across irrelevant source line changes.
- Every relationship should identify provenance and revision context.
- Schema serialization must be versioned before long-term persistence is introduced.

## Implementation status

**Implemented:** initial API/endpoint/operation/security/deprecation/Evidence models; Java DTO/object/field/constraint models; D2 relationship discovery; revision-bound snapshots; structured diff and impact records.

**Not implied by the above:** PostgreSQL persistence, multi-host storage semantics, complete Web workflows for every related quality record, or support for every source language/framework. Those are separate roadmap items.

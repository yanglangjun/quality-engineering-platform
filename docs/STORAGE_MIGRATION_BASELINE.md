# Storage Migration Baseline

## Purpose

This document is the concise entry point for the Stage 2 PostgreSQL migration. The complete code-backed storage inventory, target relational/JSONB/file boundaries, transaction and recovery invariants, future growth-domain model, tenancy boundary and vector-search guidance are maintained in [Quality Domain and Data Architecture](architecture/QUALITY_DOMAIN_AND_DATA_ARCHITECTURE.md).

## Current baseline

- Repository baseline: f5afe51463f1348b1f18831a702d6739c7bd9678.
- Project registry: SQLite via standard-library sqlite3; default .workspace/platform/projects.sqlite3.
- Business repositories: project-scoped JSON stores for quality snapshots/diffs, AI analyses, TestScenario/TestCase, RegressionPlan, ExecutionTask, verification records and executor-resource ownership events.
- Artifacts: metadata in JSON records; JUnit XML, logs, screenshots and other bytes remain filesystem artifacts.
- Source repositories and .workspace/ruoyi remain external workspaces.
- QE_VERIFICATION_ROOT defaults to .workspace/platform/verification/ for runtime coordination/locking; it is distinct from verification-records/ business records.
- These are code-defined defaults. Local .workspace runtime contents have not been inspected.

## Stage 2 design principles

1. Relational columns and constraints own identity, scope, lifecycle, relationships, concurrency, idempotency and queryable state.
2. JSONB is reserved for bounded, versioned nested payloads; do not collapse all domains into a generic document store.
3. Task state, attempt allocation, immutable snapshot reference and idempotency binding must commit atomically.
4. Append-only audit/workflow events must be transactionally consistent with their authoritative state changes.
5. ExecutionTask and VerificationRun remain separate state machines.
6. Process/container ownership must be reconciled against the real executor; PostgreSQL cannot prove an external resource is absent.
7. Artifact bytes, source checkouts, credentials and secrets remain outside ordinary relational payloads.
8. Migration must be deterministic, restartable, reconciled, backed up and restore-tested.

## Stage 2 is not authorized to implement future growth systems

Agent Runtime, Quality Experience, Knowledge extraction/publication, Quality Intelligence, strategy experiments, SaaS tenant administration, distributed runners, pgvector and React are not Stage 2 deliverables. Their extension boundaries are documented in the domain/data architecture; their actual implementation belongs to later stages.

The persistence tooling choice (SQLAlchemy 2.x + Alembic versus a lighter direct-psycopg design) remains a Stage 2 ADR decision, not a current dependency.

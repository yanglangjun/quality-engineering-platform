# Storage Migration Baseline

> Status: Adopted migration direction within the integrated architecture modernization.
> Detailed plan: [PostgreSQL Migration Plan](architecture/POSTGRESQL_MIGRATION_PLAN.md)
> Data model: [Quality Domain and Data Architecture](architecture/QUALITY_DOMAIN_AND_DATA_ARCHITECTURE.md)

## Verified current baseline

- Project Registry: SQLite via Python standard-library `sqlite3`; default `.workspace/platform/projects.sqlite3`.
- Business repositories: project-scoped JSON records for quality snapshots/assets/diffs, AI analyses, TestScenario/TestCase, RegressionPlan, ExecutionTask, verification records and executor-resource ownership data.
- Some workflow/audit records use append-only JSON/JSONL files.
- Artifact metadata is stored in records; JUnit XML, logs, screenshots and other bytes remain in filesystem storage.
- Source repositories/worktrees remain external. `.workspace/ruoyi` is an external system-under-test fixture.
- RuoYi Compose MySQL and Redis belong to the system under test, not QEP platform persistence.
- These are code-defined defaults; local `.workspace` runtime contents are not assumed to have been inspected.

## Adopted target

PostgreSQL becomes the authoritative QEP platform business database. Migrate the SQLite Project Registry and JSON/JSONL business records into relational tables with selective, bounded JSONB payloads.

Keep source checkouts, Git credentials, secrets, external process/container state and large artifact bytes outside ordinary PostgreSQL payloads. Store artifact identity, ownership, size, hash and storage key in PostgreSQL.

## Required invariants

1. Relational columns/constraints own identity, scope, lifecycle, relationships, concurrency, idempotency and queryable state.
2. JSONB is for bounded, versioned nested payloads; do not replace domain modeling with a generic document store.
3. Task state, attempt allocation, immutable snapshot reference and idempotency binding commit atomically.
4. Append-only audit/workflow events are transactionally consistent with authoritative state changes.
5. ExecutionTask and VerificationRun remain separate state machines.
6. External process/container ownership must be reconciled against the real executor; PostgreSQL cannot prove an external resource is absent.
7. Artifact bytes, source checkouts, credentials and secrets remain outside ordinary relational payloads.
8. Migration is deterministic, restartable, reconciled, backed up and restore-tested.
9. Do not use indefinite dual-write. A rollback after PostgreSQL accepts new writes must preserve/replay those writes or use a forward-fix.
10. Stable database cutover is separate, manually authorized and prohibited during ordinary development/acceptance.

## Tooling decision

WP-00 records the final persistence toolchain ADR before implementation. Preferred candidate: SQLAlchemy 2.x + Alembic + psycopg 3; direct psycopg remains an alternative only if the code-backed assessment shows the ORM/repository abstraction adds unjustified complexity.

## Delivery

PostgreSQL foundation and frontend foundation are coordinated workstreams after baseline review. Data migration and reconciliation must be accepted in an isolated environment before any stable cutover. See the integrated roadmap and task breakdown for stage gates.


## Current implementation status (2026-12-31)

- The backend Project Registry now reads and writes PostgreSQL; it no longer creates or opens the legacy SQLite file.
- The first PostgreSQL schema migration and isolated PostgreSQL CI test service are active.
- A read-only, idempotent SQLite Project Registry importer is implemented and covered by PostgreSQL-backed tests.
- GitHub Actions run [#52986368529](https://github.com/yanglangjun/quality-engineering-platform/actions/runs/52986368529) passed (571 passed, 3 skipped; PostgreSQL migration and frontend build jobs also passed).
- No user workspace SQLite file has been imported or modified. The remaining JSON/JSONL repositories are still on their original storage and will be migrated in bounded WP-11 groups.

# Storage Baseline — QEP Persistence Rebuild

> Status: Supersedes the former historical-data migration baseline
> Decision: [ADR-004](architecture/ADR-004-no-historical-data-migration.md)
> Target design: [QEP Persistence Architecture](architecture/PERSISTENCE_ARCHITECTURE.md)
> Tooling: [ADR-003](architecture/ADR-003-postgresql-persistence-tooling.md)

## Adopted direction

QEP is rebuilding its persistence architecture for the next-generation product. Historical business records are not migrated. The new system is initialized from an empty PostgreSQL database and establishes business data through its own APIs and workflows.

This decision supersedes the former requirement to migrate the legacy SQLite Project Registry and JSON/JSONL business repositories. It does not authorize deleting, truncating or modifying any existing local or stable database, workspace, artifact directory or legacy repository.

## Current implementation facts

- The backend Project Registry has a PostgreSQL persistence implementation using SQLAlchemy Core, Alembic and psycopg 3.
- A read-only SQLite Project Registry importer exists as legacy tooling. It is not part of the adopted new-system initialization path and must not be invoked automatically.
- Other legacy business domains may still contain JSON/JSONL repository implementations. Their presence is historical implementation state, not an approved target architecture.
- Large execution artifacts remain filesystem-backed; future object storage can be introduced behind an artifact-storage interface.
- Source checkouts, credentials and actual process/container state remain outside the QEP business database.
- The RuoYi MySQL/Redis services belong to the external system under test, not QEP platform persistence.

These statements describe repository implementation, not the contents or condition of any user's local workspace or database.

## Target storage boundaries

| Data | New authoritative owner |
|---|---|
| Projects, commits, Features, acceptance criteria | PostgreSQL |
| Test scenarios, tasks, attempts and execution lifecycle | PostgreSQL |
| Observations, evaluations, findings and human decisions | PostgreSQL |
| Formal audit/workflow event history | PostgreSQL |
| Artifact metadata, integrity hashes and storage keys | PostgreSQL |
| JUnit XML, logs, reports, screenshots and other large bytes | Filesystem initially; object storage adapter later |
| Source repositories and worktrees | External workspace |
| Git credentials and provider secrets | Secure environment/credential facilities |
| Actual process/container/Worker state | External executor/Worker, reconciled by QEP |
| qe-monitor transport | Explicit integration contract; not a second QEP business database |

PostgreSQL is the sole system of record for formal QEP business records. JSON/JSONL may be used for transport, bounded payloads, configuration and export/import formats, but not as a parallel authoritative repository for the same aggregate.

## Required invariants

1. A fresh database can be initialized from Alembic migrations without legacy workspace files.
2. No historical SQLite, JSON or JSONL business records are automatically imported.
3. Validated domain rules and lifecycle semantics are reimplemented and tested; legacy data shapes are not copied by default.
4. Relational constraints own identity, scope, lifecycle, relationships, idempotency and concurrency.
5. JSONB is limited to bounded, versioned nested payloads.
6. State changes and required append-only audit events commit atomically.
7. Artifact metadata is verifiably linked to durable bytes by size/hash/storage key.
8. External runtime state is reconciled against the real executor.
9. PostgreSQL and artifact storage have a coordinated backup/restore strategy.
10. No existing database or workspace is reset or deleted without separate explicit authorization.

## Delivery

1. Adopt ADR-004 and the target persistence design.
2. Prove clean PostgreSQL initialization and application startup without legacy stores.
3. Implement the minimum new domain aggregates and transaction boundaries required by the first product workflow.
4. Add artifact storage, audit, recovery and reconciliation capabilities as their owning workflows are implemented.
5. Retire legacy repository code only after replacement behavior is accepted and call-site dependencies are removed.

No bulk data migration, dual-write period or historical cutover is part of this plan.

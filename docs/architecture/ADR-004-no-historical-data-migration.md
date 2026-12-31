# ADR-004: Rebuild Persistence Without Migrating Historical Business Data

- Status: Accepted
- Date: 2027-01-01
- Scope: QEP next-generation persistence architecture
- Decision owner: repository owner
- Supersedes: historical-data migration requirements in the initial PostgreSQL modernization plan
- Related: [Persistence Architecture](PERSISTENCE_ARCHITECTURE.md), [PostgreSQL Tooling ADR](ADR-003-postgresql-persistence-tooling.md)

## Context

QEP is undergoing a product and architecture redesign, not a like-for-like database replacement. The current implementation contains a mixture of PostgreSQL Project Registry records, JSON/JSONL-backed business repositories, filesystem artifacts and external execution resources. Carrying all historical records into the redesigned system would preserve legacy schemas and lifecycle assumptions that are not necessarily part of the adopted product model.

The repository owner has decided that the new system may start with an empty business database. Historical business records are not required for normal operation of the new system.

## Decision

1. Do not migrate historical business data from the legacy SQLite database, JSON repositories or JSONL business/event stores into the new persistence model.
2. Treat the new PostgreSQL schema as a clean, versioned foundation. A fresh installation must initialize successfully from migrations with no legacy database or workspace files present.
3. Re-establish current business data through the new product workflows, APIs and explicitly versioned reference/seed data. Do not silently import legacy records during startup.
4. Preserve validated business capabilities and invariants—such as lifecycle rules, idempotency, evidence provenance, audit semantics, snapshot integrity and concurrency behavior—by redesigning and testing them in the new domain model. Data shape and implementation details may change.
5. PostgreSQL is the authoritative store for formal, queryable business records. JSON/JSONL files must not remain a parallel authoritative repository for the same business entity.
6. Filesystem or object storage remains responsible for large immutable evidence bytes, source workspaces and temporary execution data. PostgreSQL stores artifact identity, ownership, integrity metadata and storage references.
7. External runtime state remains owned by the actual executor/Worker/monitor and is reconciled through explicit contracts; a database record is not proof that an external resource exists or is absent.
8. Legacy repositories, importers and historical data may remain read-only/reference material during the transition. Do not delete or mutate them as part of this decision. Remove obsolete runtime code only after replacement behavior is implemented, verified and accepted.
9. Any future request to recover selected historical records is a separate, explicitly scoped decision and must not reintroduce an implicit full migration.

## Consequences

### Positive

- The new domain model is not constrained by legacy persistence shapes.
- No bulk data conversion, historical reconciliation or dual-write cutover is required.
- Fresh-install and reproducible test environments become first-class acceptance targets.
- Engineering effort can focus on correctness of new business workflows and transaction boundaries.

### Trade-offs

- Historical runs, findings, reports and project records will not automatically appear in the new system.
- Any historical information needed for reference must be consulted in the legacy archive/repository or manually re-established through supported workflows.
- The team must preserve business semantics deliberately; no data migration is not permission to discard validated rules.

## Required guardrails

- No automatic legacy SQLite/JSON/JSONL import on application startup.
- No runtime dependency on legacy business repositories in the new architecture.
- No dual-write between PostgreSQL and JSON/JSONL for the same aggregate.
- Fresh database initialization and core workflow tests must pass without legacy workspace data.
- PostgreSQL backup/restore and artifact-store recovery must be designed and tested from the beginning.
- Do not reset, drop or clean any existing local or stable database/workspace without a separately approved operation.

## Implementation note

ADR-003 remains valid: SQLAlchemy 2.x Core, Alembic and psycopg 3 are the adopted PostgreSQL persistence toolchain. This ADR changes the data adoption strategy, not the database technology decision.

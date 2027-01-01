# ADR-003: PostgreSQL as the Business Persistence Authority

- Status: Accepted

## Decision

QEP uses PostgreSQL as the authoritative database for all business entities, lifecycle state, task records, runs, events, evidence metadata, reports, and human decisions.

Alembic manages schema changes. PostgreSQL integration tests validate constraints, JSONB behavior, transaction semantics, concurrency, and migrations.

## Consequences

- Domain identity and relationships are represented relationally.
- Immutable snapshots and structured reports may use JSONB alongside indexed identity columns.
- Large artifact bytes may be stored in a controlled artifact store with database metadata and SHA-256 integrity.
- Task dispatch and event ingestion require transactional, idempotent persistence.
- SQLite is not used as an alternate production store or as a substitute for PostgreSQL integration tests.

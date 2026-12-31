# PostgreSQL Foundation and Persistence Rebuild Plan

> Status: PostgreSQL foundation and Project Registry PostgreSQL implementation exist; next work follows the clean persistence rebuild decision
> Decision: [ADR-004 — No Historical Business-Data Migration](ADR-004-no-historical-data-migration.md)
> Architecture: [QEP Persistence Architecture](PERSISTENCE_ARCHITECTURE.md)
> Tooling: [ADR-003 — PostgreSQL Persistence and Migration Tooling](ADR-003-postgresql-persistence-tooling.md)

## 1. Objective

Establish PostgreSQL as the authoritative business database for the next-generation QEP product. This is a domain and persistence rebuild, not a historical-data migration.

The new system must initialize from an empty PostgreSQL database. Legacy SQLite, JSON and JSONL business records are not imported. Existing legacy data and code are left untouched unless a separate cleanup operation is explicitly approved.

## 2. Existing foundation

The repository already contains:
- an independently operated PostgreSQL development Compose service;
- SQLAlchemy 2.x Core, Alembic and psycopg 3;
- versioned schema migrations;
- a PostgreSQL-backed Project Registry implementation;
- PostgreSQL-backed CI integration coverage;
- a legacy read-only SQLite Project Registry importer, which is not part of the new-system startup or data adoption path.

The presence of the importer does not imply that historical data has been imported or should be imported. Do not run it as part of the new architecture work.

## 3. Persistence rules

- PostgreSQL owns formal QEP business records and relational integrity.
- Relational columns and constraints own identity, project scope, lifecycle, relationships, idempotency, concurrency and queryable state.
- JSONB is limited to bounded, versioned nested payloads.
- Do not use a generic document table to replace domain modeling.
- Do not keep PostgreSQL and JSON/JSONL as dual authoritative stores for the same aggregate.
- Filesystem/object storage owns large artifact bytes; PostgreSQL stores metadata, hashes, ownership and storage keys.
- Source checkouts, credentials and actual external runtime state remain outside PostgreSQL.
- Database migrations are explicit release artifacts. Application startup must not silently apply destructive schema changes.

## 4. Transaction and recovery requirements

1. Task transition, attempt allocation, immutable revision/configuration binding and idempotency reservation are atomic.
2. State transitions and required append-only audit events commit in the same transaction.
3. Optimistic concurrency and uniqueness constraints protect concurrent updates and duplicate requests.
4. Execution/task state does not prove that an external process or container exists or has been removed.
5. Artifact writes use a recoverable protocol with temporary writes, checksums, metadata persistence, finalization and orphan reconciliation.
6. External dispatch and runtime operations use idempotent messages and explicit intermediate states; do not assume a distributed transaction across PostgreSQL, filesystem, Docker and qe-monitor.
7. Backup/restore covers PostgreSQL and referenced artifact bytes as one evidence-recovery problem.

## 5. Delivery stages

### P1 — Clean database foundation
- Prove Alembic can initialize an empty PostgreSQL database.
- Verify configuration, connection lifecycle, health/readiness and PostgreSQL integration-test fixtures.
- Prove application startup and health checks do not require legacy SQLite/JSON/JSONL files.
- Do not import historical records.

### P2 — Core domain persistence
- Model the minimum Project/Repository/Commit, Feature/AcceptanceCriterion and System Testing concepts needed for the first vertical slice.
- Define aggregate ownership, foreign keys, uniqueness and API contracts from actual workflows.
- Keep domain models independent of SQLAlchemy and driver APIs.

### P3 — Execution, evidence and governance
- Implement task/execution lifecycle, attempts, idempotency, audit, observations, findings and evaluations.
- Define explicit transaction and concurrency boundaries.
- Add artifact storage abstraction and metadata/byte reconciliation.
- Define qe-monitor integration only from its verified contract.

### P4 — Operational readiness
- Add backup, restore and isolated restore drills.
- Verify fresh-install workflows, failure/retry/recovery and evidence integrity.
- Retire legacy repository implementations only after replacements pass acceptance and no runtime call sites remain.

## 6. Non-goals

- Historical import from SQLite, JSON or JSONL.
- Indefinite dual-write or historical cutover.
- Moving artifact bytes, source repositories, credentials or Docker state into PostgreSQL.
- Big-bang microservice decomposition.
- Destructive cleanup of existing local or stable databases/workspaces.

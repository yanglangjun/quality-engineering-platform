# PostgreSQL Foundation and Persistence Rebuild Plan

> Status: PostgreSQL foundation and Project Registry PostgreSQL implementation exist; next work follows the clean persistence rebuild decision
> Decisions: [ADR-004 — No Historical Business-Data Migration](ADR-004-no-historical-data-migration.md), [ADR-005 — P1 Persistence Implementation Decisions](ADR-005-p1-persistence-implementation-decisions.md)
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

### P1 — PostgreSQL persistence foundation and complete Worker-claim vertical slice
- Prove Alembic can initialize an empty PostgreSQL database.
- Verify SQLAlchemy Core configuration, connection lifecycle, health/readiness and PostgreSQL integration-test fixtures.
- Implement the complete `TestScenario → TestCase → RegressionPlan → ExecutionTask → Worker Claim` backend persistence path.
- Verify transaction rollback, idempotent submission, concurrent claims, lease heartbeat/expiry/reclaim and stale-worker fencing.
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


## 7. Approved P1 implementation decisions

The repository owner confirmed the P1 decisions recorded in [ADR-005](ADR-005-p1-persistence-implementation-decisions.md):

1. **SQLAlchemy Core:** continue with SQLAlchemy 2.x Core, Alembic and psycopg 3; do not introduce ORM in P1.
2. **PostgreSQL task queue:** PostgreSQL owns durable enqueue, task state, attempts, events, worker claims and leases. Do not add Redis/RabbitMQ in P1.
3. **Complete first vertical slice:** implement `TestScenario → TestCase → RegressionPlan → ExecutionTask → Worker Claim`.

These decisions refine the older stage labels above: P1 is not infrastructure-only. It must prove the foundation through the complete backend persistence slice.

## 8. P1 implementation scope and gates

### P1-A — Persistence foundation

- Retain SQLAlchemy Core/Alembic/psycopg 3 and establish explicit connection/session lifecycle.
- Define repository interfaces/implementations and an explicit Unit of Work or equivalent transaction boundary.
- Provide isolated PostgreSQL integration fixtures and empty-database migration tests.
- Keep application startup from silently applying migrations or accessing legacy stores.
- Verify failure/rollback behavior and safe configuration handling.

### P1-B — Test assets and regression plans

- Implement project-scoped `TestScenario` and `TestCase` relational records and their ownership/validation rules.
- Implement `RegressionPlan` and ordered plan items with foreign keys, uniqueness and stable ordering.
- Use JSONB only for bounded, versioned scenario/case definitions where nested structure is genuinely required; identity, ownership, status and relationships remain relational.
- Add API contracts and PostgreSQL integration tests for CRUD, project isolation, referential integrity and ordering.

### P1-C — Durable execution task queue and worker claim

- Implement `ExecutionTask`, `ExecutionAttempt` and append-only `ExecutionTaskEvent` records.
- Bind a task to an immutable plan/revision/configuration snapshot.
- Make task creation, idempotency reservation, initial event and snapshot persistence one atomic transaction.
- Claim work using `FOR UPDATE SKIP LOCKED` in a short transaction.
- Persist worker identity, lease expiry and monotonically increasing lease epoch/fencing token.
- Define heartbeat, expiry, reclaim, retry limits and terminal states.
- Reject task/attempt writes from stale lease epochs.
- Never hold a database transaction or row lock while running an external process.

### P1-D — Vertical-slice verification

Acceptance must include:
- clean Alembic initialization against an empty PostgreSQL database;
- transaction rollback when any required task/event/idempotency write fails;
- idempotent duplicate task submission;
- concurrent claims by multiple workers without duplicate active ownership;
- lease heartbeat, expiry and safe reclaim;
- stale-worker fencing;
- restart/recovery behavior for abandoned claims;
- deterministic API contract tests and CI PostgreSQL integration tests.

The Worker Claim endpoint/protocol may be tested with lightweight test workers; P1 does not require arbitrary test workload execution, Docker runtime integration, artifact ingestion, findings/repair workflows, frontend UI or a qe-monitor contract change.

## 9. Explicit exclusions and safety

- No historical SQLite/JSON/JSONL business data import, no dual-write and no automatic legacy-file migration.
- Do not delete or modify legacy data/importer code as part of P1 unless a separate replacement and retirement change is accepted.
- Do not reset, drop, truncate or clean existing local/stable databases, containers or workspaces.
- Do not introduce Redis/RabbitMQ merely to implement the P1 task queue.
- Keep actual process/container state outside PostgreSQL; persist QEP task intent and observed lifecycle facts only.
- Keep large artifact bytes in filesystem/object storage; PostgreSQL stores artifact metadata and references.

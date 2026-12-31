# ADR-005: P1 Persistence Implementation Decisions

- Status: Accepted
- Date: 2027-01-01
- Scope: QEP P1 persistence architecture and first implementation slice
- Decision owner: repository owner
- Related: [ADR-003 — PostgreSQL Persistence and Migration Tooling](ADR-003-postgresql-persistence-tooling.md), [ADR-004 — Rebuild Persistence Without Migrating Historical Business Data](ADR-004-no-historical-data-migration.md), [Persistence Architecture](PERSISTENCE_ARCHITECTURE.md)

## Context

The P1 read-only persistence inventory confirmed that QEP currently has a PostgreSQL Project Registry foundation but still relies on multiple JSON-backed repositories for core business domains. The next step is to establish the persistence pattern through a complete, bounded business workflow rather than adding database infrastructure without proving its domain and concurrency behavior.

The repository owner explicitly confirmed the three decisions below on 2027-01-01.

## Decisions

### 1. Data access: SQLAlchemy Core

Continue with SQLAlchemy 2.x Core, Alembic and psycopg 3.

- Do not introduce SQLAlchemy ORM in P1.
- Keep domain objects and application services independent of SQLAlchemy and driver APIs.
- Repositories own SQL mapping and persistence queries.
- Explicit application transaction boundaries own commit/rollback behavior.
- Use typed SQLAlchemy Core table metadata and constraints; do not replace relational modeling with generic JSON documents.

### 2. Execution queue: PostgreSQL-backed queue

PostgreSQL is the durable queue and authoritative store for QEP task lifecycle in P1. Do not introduce Redis, RabbitMQ or another broker in this phase.

- Enqueue intent, task identity, idempotency reservation, immutable execution snapshot and initial event must commit atomically.
- Workers claim eligible tasks using a short transaction and PostgreSQL row locking with `FOR UPDATE SKIP LOCKED`.
- A claim records worker identity, lease expiry and a monotonically increasing lease epoch/fencing token.
- Heartbeats extend a valid lease; expired leases are recoverable according to explicit retry/attempt policy.
- Every state transition and its required append-only task event commit in the same transaction.
- A worker whose lease epoch is stale must not be able to mutate the current task attempt or publish a terminal result.
- External execution happens outside the database transaction. Do not hold row locks while running tests or invoking external processes.
- The database records desired work and observed lifecycle facts; it does not claim to be the source of truth for actual process/container existence.

A separate broker may be considered later only if measured throughput, latency, fan-out or operational requirements justify it. Such a change must preserve PostgreSQL as the business system of record and define an explicit transactional outbox/inbox protocol.

### 3. First implementation scope: complete persistence vertical slice

P1 implements this complete backend persistence path:

`TestScenario → TestCase → RegressionPlan → ExecutionTask → Worker Claim`

The slice includes:
- project-scoped scenario and case ownership, validation and lifecycle;
- ordered RegressionPlan membership and referential integrity;
- task creation bound to an immutable plan/revision/configuration snapshot;
- idempotent task submission;
- durable task state and append-only task events;
- attempt allocation and worker claim/lease/fencing semantics;
- deterministic PostgreSQL integration tests for transaction rollback, duplicate submission, concurrent claims, lease expiry/reclaim and stale-worker fencing;
- API contracts sufficient to create/read the domain records, submit a task and let a worker claim it.

P1 does not need to implement a full test executor, Docker runtime provider, artifact pipeline, findings/repair workflow, React UI journey or qe-monitor protocol redesign. Those remain later slices. The worker claim contract must be executable and testable without running arbitrary user workloads.

## Consequences

### Positive

- The chosen persistence approach is validated against real aggregate relationships and task concurrency, not only the Project Registry.
- PostgreSQL remains the single durable source of truth without an additional queue service.
- The first slice provides a reusable repository, transaction and worker-claim pattern for later domains.
- Scope is bounded while still testing the critical end-to-end persistence invariants.

### Trade-offs and guardrails

- PostgreSQL queue polling and row locking must be measured before any scale-out claim; do not assume it is sufficient for every future workload.
- Claim transactions must be short. Worker execution and external side effects must never occur while holding database row locks.
- Lease duration, heartbeat cadence, retry policy, maximum attempts and terminal states must be explicit configuration/domain policy, not hidden constants.
- Database migrations must be additive/versioned and tested against an empty database.
- Do not reset, drop, truncate or clean existing local/stable databases or workspaces as part of P1.
- Historical SQLite/JSON/JSONL business data remains unmigrated under ADR-004. Existing legacy files and importers remain untouched unless a separately approved retirement change is made.
- PostgreSQL is authoritative for QEP business records; external Worker/runtime state and artifact bytes remain owned by their respective systems.

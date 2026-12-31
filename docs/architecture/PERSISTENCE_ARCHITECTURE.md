# QEP Persistence Architecture

> Status: Adopted target architecture; implementation is incremental
> Date: 2027-01-01
> Decisions: [ADR-004 — Rebuild Persistence Without Migrating Historical Business Data](ADR-004-no-historical-data-migration.md), [ADR-005 — P1 Persistence Implementation Decisions](ADR-005-p1-persistence-implementation-decisions.md)
> Database tooling: [ADR-003 — PostgreSQL Persistence and Migration Tooling](ADR-003-postgresql-persistence-tooling.md)

## 1. Purpose and governing decision

QEP is rebuilding its persistence architecture for the adopted Commit-Driven Quality Engineering product. This is not a historical-data migration project.

The new system starts from an empty PostgreSQL business database. Legacy SQLite, JSON and JSONL business records are not imported. The new model is designed from current product responsibilities and validated workflows rather than copied from legacy repository/file layouts.

“No historical data migration” does not mean “discard business knowledge”. Confirmed domain rules, lifecycle invariants, evidence semantics, audit requirements, idempotency, concurrency and recovery behavior must be deliberately re-established in the new model and covered by tests.

## 2. System-of-record boundaries

| Information | Authoritative owner | Persistence |
|---|---|---|
| Projects, repository identity and configured project metadata | QEP | PostgreSQL |
| Commit/change scope, Features and acceptance criteria | QEP | PostgreSQL |
| Test plans, scenarios and scenario definitions | QEP | PostgreSQL; bounded versioned JSONB only for genuinely nested definitions |
| Tasks, attempts, scheduling intent and lifecycle | QEP | PostgreSQL |
| Executions, observations, evaluations and findings | QEP | PostgreSQL |
| Audit/workflow decisions and append-only event history | QEP | PostgreSQL |
| Artifact identity, ownership, hashes and storage references | QEP | PostgreSQL |
| JUnit XML, stdout/stderr, reports, screenshots, attachments and other large bytes | Artifact storage | Filesystem initially; object storage may be added behind an adapter |
| Source checkouts, worktrees and Git credentials | Source/workspace owner | External workspace and secure credential facilities |
| Actual process/container/Worker state | Executor/Worker/runtime provider | External runtime; QEP stores intent and observed lifecycle facts |
| qe-monitor collaboration transport | qe-monitor/QEP integration contract | Explicit transport contract; not an alternate QEP business database |

PostgreSQL is the sole authoritative store for formal QEP business records. A JSON file must not be authoritative for an aggregate that is also authoritative in PostgreSQL. JSON remains appropriate for API payloads, bounded nested values, configuration, import/export documents and temporary interchange.

## 3. Domain ownership and logical model

The initial deployment remains a modular monolith. The following are logical aggregate boundaries, not a mandate to create every table immediately.

### 3.1 Project and change context

Owns project identity, repository identity, default branch/test-branch configuration, technology metadata and immutable commit/change references.

Rules:
- A commit reference stores the full immutable SHA and repository identity.
- Mutable project configuration is distinct from immutable revision facts.
- A project may relate to many commits; a change set may group commits without assuming a one-to-one Feature mapping.

### 3.2 Product acceptance

Owns Feature, AcceptanceCriterion, business scenario linkage, acceptance evaluations and explicit human acceptance decisions.

Rules:
- Feature is the business/product acceptance unit.
- AcceptanceCriterion is versioned or otherwise historically attributable when its meaning changes.
- Automated execution outcome, criterion evaluation and authorized human sign-off are distinct facts.
- Human decisions record actor, time, scope and rationale.

### 3.3 System quality

Owns System Testing campaigns/scopes, technical scenarios, execution intent, observations, System Findings and technical evaluations.

Rules:
- System Testing and Acceptance Testing have separate purposes and conclusions even when sharing an execution or raw evidence.
- A missing observation is not automatically a defect.
- AI hypotheses are not deterministic test outcomes or human decisions.

### 3.4 Execution orchestration

Owns task lifecycle, attempt allocation, scheduling intent, cancellation/retry semantics and the relationship between task, exact revision, scenario and execution.

Rules:
- ExecutionTask and VerificationRun (or their successor concepts) are distinct state machines unless a future domain decision explicitly merges their responsibilities.
- External process/container state is not inferred from task status.
- Retry behavior is domain-aware and idempotent; side-effecting scenarios are not blindly retried.

### 3.5 Evidence and artifacts

Owns normalized observations, provenance, artifact metadata and links from conclusions to supporting evidence.

Rules:
- Evidence records identify source, collection time, project/revision/task/execution scope and integrity metadata as applicable.
- Large immutable bytes stay outside PostgreSQL.
- An artifact record without retrievable bytes is an incomplete evidence reference and must be detectable.
- Corrections create a new parse/reconciliation version or superseding record rather than silently rewriting accepted evidence.

### 3.6 Governance and audit

Owns policy-versioned evaluations, append-only workflow/audit events, approvals and human decisions.

Rules:
- An authoritative state transition and its required audit event commit atomically.
- Actor attribution is explicit; do not use a universal hard-coded actor as the long-term identity model.
- Current-state projections may be updated transactionally, while the audit history remains append-only.

## 4. Relational modeling rules

Use PostgreSQL relational columns, constraints and foreign keys for:
- aggregate identity and project/workspace scope;
- lifecycle status, version and timestamps;
- ownership and relationships;
- uniqueness, idempotency and attempt numbering;
- queryable filters and stable ordering;
- optimistic concurrency and append-only audit identity.

Use JSONB only for bounded, versioned structures whose internal fields are not independently central to relational integrity or high-value querying, for example:
- a scenario's ordered step/assertion configuration;
- an immutable, versioned request or execution configuration snapshot;
- adapter-specific metadata with an explicit schema version;
- validated AI output payloads retained alongside typed conclusions.

Do not use a generic documents table as a replacement for domain modeling. Do not place unbounded logs, reports or artifact bytes in JSONB. Promote fields into relational columns when they become part of identity, lifecycle, authorization, uniqueness, joins or routine filtering.

Use SQLAlchemy 2.x Core, Alembic and psycopg 3 as specified by ADR-003. Domain objects remain independent of SQLAlchemy and database-driver APIs. Repositories map between domain records and relational rows; transaction orchestration belongs at explicit application/unit-of-work boundaries.

## 5. Transaction and consistency boundaries

The following operations require explicit transaction design and integration tests against PostgreSQL:

1. Task transition, attempt allocation, immutable revision/configuration binding and idempotency-key reservation are atomic.
2. A formal state change and its required append-only audit/workflow event commit in the same transaction.
3. Optimistic concurrency uses a version or compare-and-swap condition; stale updates fail explicitly.
4. Uniqueness constraints protect duplicate task submissions, attempts, event sequence numbers and other domain-defined idempotency boundaries.
5. Evaluation records identify the exact execution/evidence and policy version they evaluate.
6. Artifact metadata is committed only after the byte-store protocol has produced a verifiable object, or is explicitly marked pending under a recoverable upload state.
7. External runtime operations use an outbox/inbox or equivalent durable dispatch protocol where needed; database commit and external side effect are not falsely represented as one atomic transaction.
8. Reconciliation detects orphaned runtime resources, missing artifact bytes and incomplete dispatches without assuming database state alone is authoritative.

Do not create a distributed transaction across PostgreSQL, filesystem/object storage, Docker or qe-monitor. Use idempotent operations, explicit intermediate states, retries, checksums and reconciliation.

## 6. Artifact storage protocol

Initial implementation uses a configured filesystem root behind an artifact-storage interface. The interface must not expose host paths to the browser.

Recommended write lifecycle:
1. Authorize the artifact owner and allocate an artifact identity.
2. Stream bytes to a temporary location within the managed storage boundary.
3. Compute size and SHA-256 while streaming.
4. Validate type/size policy and finalize to an immutable storage key.
5. Persist metadata and the finalized storage key in PostgreSQL.
6. Reconcile abandoned temporary files and metadata/byte mismatches.

The implementation may use a recoverable pending metadata state when ordering requirements demand it. It must never claim an artifact is complete before its bytes are durable and verified.

A later object-storage adapter (for example S3-compatible storage) may replace the filesystem implementation without changing domain ownership or public artifact identity.

## 7. Events, collaboration and external execution

Formal QEP business events and audit history belong in PostgreSQL. Event records should be append-only and carry aggregate identity, event type/version, sequence or concurrency identity, actor/system origin, timestamp and a bounded payload.

The qe-monitor collaboration mechanism is an integration/transport boundary, not a second source of truth for QEP business state. Its message delivery, acknowledgements, retry and report transport must be defined by the actual qe-monitor contract. Do not mechanically transplant legacy JSONL paths or assume that every transport message is a permanent business event. Persist the QEP-side task, dispatch identity, received report reference and human acceptance decision according to their respective lifecycles.

The executor/Worker owns actual process and container lifecycle. QEP stores desired operation, ownership/correlation identifiers and observed results, then reconciles with the executor. A completed task does not prove that a container was removed; a missing row does not prove that a process is absent.

## 8. Empty-database initialization and reference data

A fresh installation must be able to:
- create the database schema using Alembic from an empty database;
- start the backend without any legacy SQLite, JSON repository or old workspace directory;
- pass health/readiness checks without silently creating legacy stores;
- create a project and complete the first supported workflow through the new APIs;
- load only explicitly versioned, deterministic reference/seed data where required.

Seed data is limited to product-owned dictionaries, built-in policies or other reviewed reference data. It must be idempotent, versioned and distinguishable from user-created business records. Do not seed historical projects, runs, findings or reports.

Do not automatically drop, truncate, reset or overwrite an existing database as part of normal startup or migration commands. Any local database reset is a separately authorized operation.

## 9. Backup, restore and retention

Design backup and recovery before production adoption:
- PostgreSQL backup cadence, retention, encryption, access control and off-host copy;
- artifact-store backup and retention;
- a consistency strategy linking database artifact metadata to stored bytes;
- restore order and verification of foreign keys, artifact existence, sizes and hashes;
- periodic isolated restore drills;
- retention/deletion rules for sensitive execution evidence and derived reports.

A PostgreSQL backup without its referenced artifact bytes is not a complete QEP evidence backup.

## 10. No historical data migration

The new architecture does not require:
- importing the old SQLite Project Registry;
- converting old JSON business repositories into tables;
- importing old JSONL task/audit streams;
- migrating old execution results, findings, reports or artifact metadata.

Legacy data may remain in its original repository/workspace as read-only historical reference, subject to the owner's retention decision. It is not part of new-system startup, runtime, tests or business truth. No existing local/stable data may be deleted or reset without explicit authorization.

## 11. Delivery sequence and acceptance gates

### P0 — Architecture contract
- Adopt ADR-004 and this design.
- Reconcile older roadmap/storage documents so they no longer promise historical data migration.
- Record the actual current PostgreSQL foundation and Project Registry status without implying historical records were imported.
- No runtime code or database mutation.

### P1 — Persistence foundation and test-asset-to-Worker-claim vertical slice
- Confirm SQLAlchemy Core connection/configuration, health/readiness and Alembic behavior.
- Prove schema creation from an empty PostgreSQL database.
- Establish repository and Unit-of-Work patterns and PostgreSQL integration-test fixtures.
- Implement the complete `TestScenario → TestCase → RegressionPlan → ExecutionTask → Worker Claim` backend persistence slice, including idempotency, append-only task events, attempts, leases and fencing.
- Prove rollback, concurrent claim, lease expiry/reclaim and stale-worker rejection.
- Prove the application has no hidden dependency on legacy workspace files for startup.

### P2 — Core project/change and product domains
- Define and implement the minimum Project/Repository/Commit, Feature/AcceptanceCriterion and System Testing contracts needed by the first vertical slice.
- Add constraints and tests from actual workflows; avoid speculative full-schema design.

### P3 — Execution, evidence and governance
- Implement task/execution lifecycle, attempts, idempotency, audit, evidence and evaluation with explicit transaction boundaries.
- Add artifact storage adapter and reconciliation.
- Define the qe-monitor dispatch/report integration against its verified contract.

### P4 — Workflow acceptance and legacy retirement
- Verify fresh-install core journeys, failure/retry/recovery, backup/restore and evidence integrity.
- Remove legacy runtime repository paths only after their replacements are accepted and no production call sites remain.
- Preserve legacy documentation/archive as required; do not perform bulk historical import.

## 12. Non-goals

- Big-bang microservice decomposition.
- A generic document database layered over PostgreSQL.
- Moving source repositories, credentials, Docker state or large artifact bytes into PostgreSQL.
- Rebuilding qe-monitor or guessing its private transport schema.
- Full SaaS tenancy, billing or enterprise RBAC before a demonstrated product requirement.
- Historical business-data migration or automatic legacy import.


## 13. P1 approved implementation decisions and first vertical slice

The implementation choices and scope in [ADR-005](ADR-005-p1-persistence-implementation-decisions.md) are accepted and govern P1. Where the earlier delivery sequence in Section 11 describes P1 as foundation-only and execution as a later phase, ADR-005 and this section refine that sequence: P1 must prove the persistence foundation through one complete backend vertical slice.

### 13.1 Technology and transaction pattern

- Data access is SQLAlchemy 2.x Core + Alembic + psycopg 3. SQLAlchemy ORM is not introduced in P1.
- Domain objects and application services remain database-library independent.
- Repositories encapsulate SQL mapping and query logic.
- Explicit application/unit-of-work boundaries own transaction commit and rollback.
- PostgreSQL remains the only authoritative store for formal QEP business records.

### 13.2 PostgreSQL task queue

PostgreSQL is both the durable task queue and the task business system of record for P1. No Redis/RabbitMQ dependency is added.

- Task submission atomically persists task identity, idempotency reservation, immutable execution snapshot and initial event.
- Worker claim uses a short transaction with `FOR UPDATE SKIP LOCKED`.
- A claim records worker identity, lease expiry and monotonically increasing lease epoch/fencing token.
- Heartbeat, lease expiry, retry/attempt allocation and terminal transitions have explicit state rules.
- Task state and its append-only event are committed atomically.
- Stale lease epochs cannot update the active task attempt or publish terminal results.
- No database transaction or row lock is held while a Worker executes external work.
- PostgreSQL stores task intent and observed lifecycle facts; the external runtime remains authoritative for actual process/container state.

A future broker is a separately justified architecture change and must use a transactional outbox/inbox boundary without becoming a second business system of record.

### 13.3 P1 vertical slice

The first complete persistence slice is:

`TestScenario → TestCase → RegressionPlan → ExecutionTask → Worker Claim`

It includes project-scoped scenario/case records, ordered plan membership, immutable task snapshots, idempotent submission, task events, attempt allocation, worker claim/lease/fencing and API contracts for the supported operations.

P1 acceptance requires PostgreSQL integration tests for:
- empty-database Alembic initialization;
- repository constraints and project-scope isolation;
- transaction rollback across task plus event/idempotency writes;
- duplicate submission with the same idempotency key;
- concurrent workers claiming distinct eligible tasks without duplicate active claims;
- lease heartbeat, expiry and reclaim;
- rejection of writes from a stale lease epoch;
- recovery behavior after a Worker disappears.

The slice proves durable queue and claim semantics; it does not require a full executor, Docker runtime, artifact pipeline, findings/repair workflow, React journey or qe-monitor protocol redesign.

### 13.4 Updated P1/P2 boundary

P1 now includes the persistence foundation and the vertical slice above. Later execution of real test workloads, runtime providers, artifact/evidence processing, findings/repair domains and frontend journeys remain subsequent work packages. This is a scope refinement, not permission to bypass independent acceptance or alter existing stable services/data.

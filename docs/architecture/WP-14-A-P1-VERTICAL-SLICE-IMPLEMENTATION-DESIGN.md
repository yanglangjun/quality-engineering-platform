# WP-14-A: P1 Persistence Vertical Slice Implementation Design

- Status: Draft for repository-owner review
- Date: 2027-01-01
- Baseline: `main` at `9b3099d9c568b48f5d2dca64a84219cabe26868`
- Governing decisions: ADR-004, ADR-005
- Scope: `TestScenario → TestCase → RegressionPlan → ExecutionTask → Worker Claim`
- This document is a design artifact. It does not authorize database resets, historical-data import, runtime cutover, or modification of stable environments.

## 1. Executive decision

Implement the first complete PostgreSQL persistence slice as a set of SQLAlchemy Core repositories and explicit application transaction services. PostgreSQL becomes authoritative for the scenario, case, regression-plan, task, attempt, and task-event records created through the new path.

The implementation is additive:
- Add a new Alembic revision after `0001_projects`.
- Add PostgreSQL metadata and repositories for the P1 aggregates.
- Route the supported new-system API path through those repositories.
- Keep the old JSON repositories and their files intact as historical/reference code; do not import them and do not dual-write.
- Remove the legacy test-asset auto-import call from the new runtime path only after PostgreSQL-backed service wiring is ready.
- Do not implement a full executor, Docker runtime, artifact pipeline, findings/repair workflow, React journey, or qe-monitor protocol redesign in this slice.

The current Project Registry remains the parent project identity source. The existing `projects.sqlite3` attribute in `ProjectRegistry` is a filesystem-root compatibility attribute; production database connections are created from `QE_DATABASE_URL` and use PostgreSQL.

## 2. Read-only implementation inventory

The following observations were confirmed from the current source tree at the baseline SHA.

### 2.1 PostgreSQL foundation

- `src/api_discovery/persistence/database.py`: validates `QE_DATABASE_URL`, requires `postgresql+psycopg`, creates a SQLAlchemy engine with `pool_pre_ping`, and exposes a connectivity check.
- `src/api_discovery/persistence/metadata.py`: currently declares only the `projects` table.
- `migrations/versions/0001_create_projects.py`: creates the Project Registry table and index.
- `migrations/env.py`: imports persistence metadata for Alembic autogeneration and requires `QE_DATABASE_URL`.
- `web/server.py`: checks PostgreSQL connectivity and that the `projects` table exists; it does not run Alembic automatically.
- `projects/service.py`: uses SQLAlchemy Core directly for Project Registry reads and writes.

### 2.2 TestScenario and TestCase

- Domain records are frozen dataclasses in `test_assets/models.py`.
- Scenario and case validation already covers IDs, project ownership, lifecycle values, case priority, non-empty steps, unique step/assertion IDs, ordered steps, and the approved-case assertion requirement.
- Nested step configuration, assertions, test data, and reference collections are bounded domain payloads suitable for versioned JSONB columns in this slice.
- `TestAssetService` currently uses `JsonTestAssetRepository` for list/get/status updates and proposal conversion.
- Its `_repository()` method currently calls `migrate_legacy_project_assets()` on every access. This is an API-runtime legacy import path and must not be invoked by the PostgreSQL-backed service.
- Proposal conversion currently creates a scenario and case in separate file writes. The PostgreSQL implementation must create both atomically.

### 2.3 RegressionPlan

- `RegressionPlan` and `JsonRegressionPlanRepository` are in `test_assets/regression_plans.py`.
- Plan creation validates project scope, candidate membership, approved case status, duplicate selection, and selected-case fingerprints.
- The plan captures Diff/snapshot/revision references, selected case IDs, per-case fingerprints, selection/request fingerprints, status and actor.
- Plan staleness is currently recomputed by comparing current Diff/snapshot/candidate/case state.
- The selected case IDs are currently sorted; the new relational model will preserve the accepted selection order explicitly through a position column. API ordering must be deterministic and the selection order must be defined at creation.
- The current RegressionSelectionService remains an upstream source for Diff and quality-asset impact information in this slice. Its own persistence migration is outside WP-14.

### 2.4 ExecutionTask and worker behavior

- `verification/execution_tasks.py` stores task JSON, immutable snapshot files, lock files and operator-resolution records. Its module explicitly describes the repository as single-host/single-service-process only.
- Existing task semantics include idempotency keys, request fingerprints, immutable snapshots, task versions, task states, worker identity, lease epoch, quarantine and operator-resolution audit data.
- `verification/durable_execution.py` coordinates enqueue and local worker threads. It allocates task/run IDs and attempt numbers, writes the snapshot before committing the task JSON, and uses process/file locks.
- The current worker implementation is not a PostgreSQL queue and must not be reused as the P1 concurrency mechanism.
- The current web route can list/read task records, but the explicit task start route returns HTTP 503 because a configured Docker execution environment is unavailable.
- P1 will provide durable enqueue and claim/lease behavior without executing arbitrary user workloads.

### 2.5 Existing test constraints

- `tests/conftest.py` uses a session PostgreSQL engine and an autouse fixture that deletes Project Registry rows before and after every test. New FK-backed integration tests need deliberate cleanup of child rows before parent projects; the current fixture cannot simply be assumed to remain sufficient.
- Existing PostgreSQL tests verify URL validation, engine creation and the current `projects` metadata. They do not yet prove the full P1 schema or queue behavior.
- PostgreSQL integration tests must use isolated test databases/schemas or explicitly scoped fixtures. They must never reset or clean a developer/stable database.

## 3. Proposed relational model

All P1 tables use PostgreSQL-native types, named constraints and project-scoped foreign keys. IDs remain application-generated strings/UUIDs; no database sequence is required.

### 3.1 `test_scenarios`

Purpose: authoritative scenario aggregate.

Key fields:
- `project_id`, `scenario_id` — composite primary key.
- `name`, `objective`, `description`, `status`.
- `api_refs`, `schema_refs`, `risk_refs`, `requirement_refs`, `revision_refs`, `tags`, `evidence_refs` — JSONB arrays with application validation.
- `source_analysis_id`, `source_proposal_id`, `source_diff_id`, `source_context_fingerprint`.
- `created_at`, `updated_at`, `version`.

Constraints/indexes:
- FK `project_id → projects.project_id`.
- Unique source-proposal identity within a project where both source identifiers are present, so proposal conversion is idempotent.
- Check allowed lifecycle values and positive version.
- Index by `(project_id, status, updated_at)`.

### 3.2 `test_cases`

Purpose: authoritative reusable test-case aggregate.

Key fields:
- `project_id`, `case_id` — composite primary key.
- `scenario_id` — required parent scenario.
- `name`, `objective`, `description`, `status`, `priority`.
- `steps`, `assertions`, `preconditions`, `test_data` — JSONB, with explicit payload versioning and domain validation before persistence.
- `api_refs`, `schema_refs`, `risk_refs`, `requirement_refs`, `revision_refs`, `tags`, `evidence_refs` — JSONB arrays.
- Source proposal/context fields and timestamps/version.

Constraints/indexes:
- Composite FK `(project_id, scenario_id) → test_scenarios(project_id, scenario_id)`.
- Check allowed lifecycle and priority values; positive version.
- Index by `(project_id, scenario_id, status)`.
- Approved-case assertion requirement remains a domain invariant; it is validated in the service/domain layer because assertions are nested JSONB.

### 3.3 `regression_plans`

Purpose: authoritative selected regression plan and its immutable source binding.

Key fields:
- `project_id`, `plan_id` — composite primary key.
- `diff_id`, `base_snapshot_id`, `head_snapshot_id`, `base_revision`, `head_revision`.
- `selection_fingerprint`, `request_fingerprint`.
- `changed_assets`, `impacted_assets`, `impacted_asset_keys`, `coverage_gaps`, `stale_reasons` — bounded JSONB payloads.
- `status`, `created_at`, `created_by`, `note`, `version`.

Constraints/indexes:
- FK `project_id → projects.project_id`.
- Unique `(project_id, request_fingerprint)` for idempotent plan creation.
- Check plan lifecycle values and positive version.
- Index by `(project_id, status, created_at)`.

### 3.4 `regression_plan_items`

Purpose: normalized, ordered membership and immutable case binding for a plan.

Key fields:
- `project_id`, `plan_id`, `position`, `case_id`.
- `case_updated_at`, `case_fingerprint` captured at plan creation.

Constraints:
- Composite primary key `(project_id, plan_id, position)`.
- Unique `(project_id, plan_id, case_id)`.
- Composite FK to `regression_plans`.
- Composite FK `(project_id, case_id) → test_cases`.
- Non-negative position and SHA-256 fingerprint format validation.

Plan membership is immutable after creation in P1. A changed selection creates a new plan; staleness is a state transition on the existing plan, not an in-place rewrite of its selected members.

### 3.5 `execution_tasks`

Purpose: durable queue item and authoritative task lifecycle.

Key fields:
- `task_id` — primary key.
- `project_id`, `plan_id` — project-scoped plan FK.
- `run_id` — stable correlation ID for a future executor integration; no P5 executor is invoked by P1.
- `status`, `operation`, `actor`.
- `idempotency_key`, `request_fingerprint`.
- `snapshot_schema_version`, `snapshot_payload` (JSONB), `snapshot_digest`.
- `current_attempt_number` (zero before first claim), `lease_epoch` (monotonically increasing).
- `worker_id`, `lease_expires_at`, `created_at`, `updated_at`, `version`.

Constraints/indexes:
- Composite FK `(project_id, plan_id) → regression_plans`.
- Unique idempotency scope `(project_id, plan_id, actor, operation, idempotency_key)`, matching the current enqueue scope.
- Unique `run_id`.
- Check allowed task states, operation values, non-negative attempt/lease counters and positive version.
- Partial queue index for claimable `queued` tasks ordered by `created_at`.
- Partial lease index for active tasks with non-null `lease_expires_at`.

The snapshot is a bounded, versioned immutable business record, not a generic document store. Its digest is calculated from canonical JSON and verified on read. The snapshot binds the exact plan selection, case fingerprints, Diff/revision references and execution configuration known at enqueue time.

### 3.6 `execution_task_attempts`

Purpose: durable history of each worker claim/attempt.

Key fields:
- `task_id`, `attempt_number` — composite primary key.
- `worker_id`, `lease_epoch`, `status`.
- `claimed_at`, `last_heartbeat_at`, `lease_expires_at`, `finished_at`.
- `failure_code`, `failure_detail` (bounded text where applicable).

Constraints:
- FK `task_id → execution_tasks.task_id`.
- Unique `(task_id, lease_epoch)`.
- Positive attempt number and lease epoch.
- Only one active attempt per task, enforced by a partial unique index for active attempt states.

A task is the logical queue item. Each successful claim allocates a new attempt row. An expired attempt is retained as history; reclaim allocates the next attempt and increments the task fencing epoch. This differs from the legacy file model where each enqueue/task record carried an attempt number.

### 3.7 `execution_task_events`

Purpose: append-only lifecycle and audit events.

Key fields:
- `event_id` — primary key.
- `task_id`, `sequence_number`, `event_type`, `occurred_at`, `actor_type`, `actor_id`, `payload` (bounded JSONB).
- Optional `attempt_number` and `lease_epoch` for attempt-scoped events.

Constraints:
- FK `task_id → execution_tasks.task_id`.
- Unique `(task_id, sequence_number)`.
- Append-only repository contract; no update/delete API.
- Event insert and corresponding task/attempt state transition occur in the same transaction.

Heartbeat refreshes the attempt lease and `last_heartbeat_at`; it need not append an event for every heartbeat. Claim, expiry, reclaim, retry allocation and terminal transition are events.

## 4. Domain and repository boundaries

Keep dataclasses and application services independent of SQLAlchemy.

Proposed modules:
- `persistence/metadata.py`: Core table declarations and indexes.
- `persistence/repositories/test_assets.py`: scenario and case mapping/query operations.
- `persistence/repositories/regression_plans.py`: plan and ordered-item persistence.
- `persistence/repositories/execution_queue.py`: enqueue, claim, heartbeat, expiry/reclaim, fenced transitions and event reads.
- `persistence/unit_of_work.py`: explicit transaction boundary exposing repositories over one SQLAlchemy Connection.
- `test_assets/service.py`: application/domain orchestration, using injected repositories/UoW rather than constructing JSON repositories.
- `verification/task_queue.py`: queue application service and worker-facing contract; no executor dependency.

Repository methods accept a SQLAlchemy Connection supplied by the Unit of Work. Repositories do not call `engine.begin()`, commit, or open hidden connections. A service operation owns one explicit transaction for all records that must be atomic.

Do not introduce ORM models or a generic repository framework. Keep table definitions and SQL explicit.

## 5. Transaction protocols

### 5.1 Proposal conversion: Scenario + Case

1. Load and validate the approved AI proposal from the existing analysis source.
2. Construct both domain objects and validate all fields.
3. Begin one PostgreSQL transaction.
4. Insert scenario and case with deterministic source-proposal identity.
5. On exact idempotent replay, return the existing pair; on conflicting identity/content, return a conflict.
6. Commit both or neither.

The analysis repository is an upstream read dependency in this slice. It is not dual-written or migrated here.

### 5.2 Scenario/Case lifecycle update

1. Load the current row within the transaction.
2. Validate the requested lifecycle transition.
3. Update with `WHERE version = expected_version` and increment version.
4. If rowcount is zero, raise a concurrency conflict.
5. Commit.

The public API may continue accepting `expected_updated_at` during compatibility, but the persistence concurrency guard is the integer version. A later API contract revision may expose `expected_version` directly.

### 5.3 RegressionPlan creation

1. Read the current Diff/snapshot/candidate information through the existing RegressionSelectionService.
2. Load selected cases from PostgreSQL and verify project scope, approved status and current fingerprints.
3. Build a canonical selection/request fingerprint.
4. Begin one transaction.
5. Insert the plan and ordered `regression_plan_items`.
6. If the unique request fingerprint already exists, compare the canonical request and return the existing plan; otherwise report an idempotency conflict.
7. Commit.

Plan stale checks re-read the upstream Diff source and PostgreSQL case rows. When a case or upstream snapshot changes, update plan status/reasons with optimistic versioning. Never rewrite the frozen plan items.

### 5.4 Task enqueue

1. Validate project and plan scope; require a ready, non-stale plan.
2. Construct a canonical immutable snapshot from the plan and its ordered items.
3. Calculate request fingerprint and snapshot digest.
4. Begin one transaction.
5. Reserve the idempotency scope through the unique constraint.
6. Insert the queued task and its initial `task_enqueued` event.
7. Commit once. No separate file write or out-of-transaction event is the commit point.

Same key + same request returns the original task. Same key + different request returns HTTP 409. A transaction failure leaves no task, attempt, event or idempotency reservation.

### 5.5 Worker claim

Within a short transaction:
1. Select the oldest eligible queued task using `FOR UPDATE SKIP LOCKED`.
2. Lock/update the task row and increment `lease_epoch`.
3. Allocate the next attempt number and insert the active attempt with worker identity, claim time and lease expiry.
4. Update task status/current attempt/worker/lease/version.
5. Append `task_claimed` event with the new attempt and lease epoch.
6. Commit and return the task claim plus immutable snapshot.

No test execution, process launch, Docker call, network workload or other external side effect occurs while this transaction or row lock is open.

### 5.6 Heartbeat and fencing

A heartbeat/update is accepted only when all of the following match the current database state:
- task ID;
- current attempt number;
- worker ID;
- lease epoch;
- active task/attempt status;
- lease has not already expired according to database time.

Use a conditional UPDATE/CAS predicate, not a read-then-write check in application memory. A stale epoch, wrong worker, prior attempt, or expired lease affects zero rows and returns a conflict. The database clock is authoritative for lease comparisons.

Every worker-originated transition (including terminal publication) carries the same fencing tuple. A stale worker cannot update the current attempt, task status or terminal result.

### 5.7 Lease expiry and reclaim

A bounded reaper transaction selects expired active tasks with `FOR UPDATE SKIP LOCKED`. It marks the old attempt expired, then either:
- returns the task to `queued` if retry policy permits; or
- moves it to a configured terminal/attention state when the attempt limit is exhausted.

The task event, attempt transition and task transition commit atomically. The next claim creates a new attempt and increments the fencing epoch. P1 policy values (lease duration, heartbeat interval and maximum attempts) must be explicit configuration with validation; no hidden constants.

## 6. State model and invariants

Initial task states:
- `queued`
- `claimed`
- `running` (reserved for a later executor integration; P1 claim-only worker need not launch execution)
- `completed`
- `failed`
- `interrupted`
- `needs_attention`

Allowed transitions for P1:
- enqueue → `queued`
- `queued` → `claimed`
- `claimed` → `queued` on verified lease expiry/reclaim, or a terminal/attention state under explicit policy
- `claimed` → `running` only when an executor integration is introduced; do not imply that P1 has executed tests
- worker/operator terminal transitions require current fencing/authorization and an append-only event

Core invariants:
1. Project ownership is enforced by composite foreign keys, not only application filters.
2. A case must reference a scenario in the same project.
3. A plan item must reference a case in the same project.
4. A plan's ordered membership and case fingerprints are immutable after creation.
5. Task snapshot and digest are immutable after enqueue.
6. Idempotency reservation, task row and initial event are atomic.
7. Every successful claim has one attempt row and one unique fencing epoch.
8. Only the current unexpired worker/attempt/epoch may heartbeat or publish a transition.
9. Every task/attempt state transition and its required event commit atomically.
10. Event history is append-only.
11. External execution does not hold a database transaction or row lock.
12. PostgreSQL stores QEP task intent and observed lifecycle facts, not actual process/container existence.

## 7. API contract proposal

Preserve existing project-scoped test-asset URL namespace where practical.

### Existing user-facing APIs to retain

- `GET /api/projects/{project_id}/quality-assets/test-assets`
- `GET /api/projects/{project_id}/quality-assets/test-assets/{scenarios|cases}/{asset_id}`
- `PATCH /api/projects/{project_id}/quality-assets/test-assets/{scenarios|cases}/{asset_id}/status`
- `POST /api/projects/{project_id}/quality-assets/test-assets/analyses/{analysis_id}/proposals/{proposal_id}/convert`
- Existing regression-plan list/get/create routes.

Response shapes should remain compatible unless an explicit API version/contract change is accepted.

### Task APIs

- `POST /api/projects/{project_id}/quality-assets/test-assets/regression-plans/{plan_id}/execution-tasks`
  - Requires `Idempotency-Key`.
  - Body contains the operation and actor context accepted by the current API policy.
  - Returns the existing task on an identical replay; returns 409 for key reuse with a different request or a plan that is not ready.
- Existing GET task collection/detail routes read from PostgreSQL and expose ordered events/attempt summaries through explicit read APIs.

### Worker API

Proposed internal endpoint:
- `POST /api/internal/worker/claims`
  - Requires a configured worker credential and worker identity.
  - Returns one claim or an explicit empty-queue response.
  - Response includes task ID, attempt number, lease epoch, lease expiry, snapshot digest and the immutable snapshot.
- `POST /api/internal/worker/tasks/{task_id}/heartbeat`
  - Requires attempt number and lease epoch; worker identity comes from the authenticated worker context.
  - Returns the renewed lease or 409 for stale/expired ownership.

The current web server has no general user/worker identity framework. Before exposing these routes, implement a narrowly scoped worker-token check (for example, a dedicated `QE_WORKER_TOKEN` and constant-time comparison) and never trust an arbitrary caller-supplied worker identity without authentication. Do not expose the claim route unauthenticated. If the repository owner prefers an in-process worker service for the first commit, keep the same request/response DTO contract and defer only the HTTP adapter.

P1 does not expose arbitrary command execution, Docker parameters, workspace paths or executor selection through the worker API.

## 8. Alembic and runtime composition

- Add one additive migration after `0001_projects`; do not edit the historical initial migration.
- Import the new table metadata through `persistence/__init__.py` so Alembic sees the complete metadata.
- Keep startup behavior fail-closed: the application checks schema availability but does not silently run migrations.
- Test `alembic upgrade head` against a newly created isolated empty PostgreSQL database.
- Do not run migrations against a developer/stable database as part of automated tests.
- Inject one engine/Unit of Work into services from the composition root. Avoid repositories independently constructing engines.
- Preserve the current Project Registry behavior and do not change the compatibility storage-root attribute as part of this slice.

## 9. Test plan and acceptance gates

### Unit tests

- Domain validation and serialization round trips for scenarios/cases/plans/tasks.
- Project-scope and lifecycle validation.
- Canonical snapshot/fingerprint stability and digest verification.
- State-transition matrix and invalid transition rejection.
- API request validation and worker credential rejection.

### PostgreSQL integration tests

Run against a dedicated ephemeral/isolated PostgreSQL database:
1. Empty database → Alembic upgrade → all P1 tables and constraints exist.
2. Scenario + case proposal conversion commits atomically; injected failure leaves neither.
3. Cross-project scenario/case/plan references are rejected by database constraints.
4. Optimistic version conflict rejects stale scenario/case/plan updates.
5. Ordered plan items survive round trip exactly.
6. Plan creation is idempotent under concurrent identical requests.
7. Task enqueue is idempotent under concurrent identical requests.
8. Reusing an idempotency key with a different fingerprint returns conflict.
9. Injected failure between task/event writes rolls back both.
10. Concurrent claimers cannot claim the same queued task.
11. Claim writes task, attempt and event atomically.
12. Heartbeat succeeds only for the current unexpired fencing tuple.
13. Expired lease is reaped and reclaimed with a higher attempt number and lease epoch.
14. Previous worker cannot heartbeat or publish a terminal result after reclaim.
15. Attempt exhaustion follows the explicit configured policy.
16. No executor, Docker or arbitrary user workload is invoked by the P1 worker-claim tests.

### Test isolation

The current GitHub Actions workflow already provisions a disposable PostgreSQL 16 service for each job; the schema-migration job starts from an empty database. The current autouse fixture deletes `projects` rows, so it must be revised before adding FK-backed tables: clean P1 child tables in dependency order or use test-specific isolated fixtures with unique project IDs. Never use `TRUNCATE ... CASCADE`, drop schemas, or broad cleanup against a developer/stable database. Local integration tests must require an explicitly configured disposable test database and fail closed rather than guessing from a developer's default connection.

### Acceptance

- New P1 workflow is fully PostgreSQL-backed and does not read/write legacy test-asset, regression-plan or execution-task JSON stores.
- No automatic legacy import is invoked by the new runtime path.
- No dual-write exists.
- Empty-database migration and all deterministic PostgreSQL tests pass.
- Worker claim/lease/fencing behavior is demonstrated with concurrent integration tests.
- Existing non-P1 JSON domains and qe-monitor transport remain untouched.
- Claude `/verify-commit <SHA>` independently verifies the target commit; ChatGPT does not claim acceptance before CI and independent verification complete.

## 10. Implementation sequence

1. **WP-14-A1 — Persistence contract and table metadata**: finalize names/constraints; add Core metadata and Alembic migration; empty-database migration tests.
2. **WP-14-A2 — Scenario/Case repositories and services**: transactional proposal conversion, list/get, lifecycle update, optimistic versioning; remove runtime auto-import from the new service path.
3. **WP-14-A3 — RegressionPlan repository/service**: ordered plan items, immutable fingerprints, idempotent creation and stale detection.
4. **WP-14-A4 — Execution queue**: task snapshot, idempotent enqueue, attempts, events, claim, heartbeat, expiry/reclaim and fencing.
5. **WP-14-A5 — API composition and acceptance**: user APIs, authenticated worker contract, PostgreSQL integration tests, CI and Claude verification.

Each implementation step is additive and must not reset or clean existing databases, legacy files, containers or workspaces.

## 11. Review points requiring repository-owner approval

The architecture decisions in ADR-005 remain fixed. The following are implementation details to confirm before coding:

1. **Task/attempt model**: this design uses one logical `execution_tasks` row with one `execution_task_attempts` row per successful claim/reclaim. This is preferable to carrying one task row per attempt because it gives a stable idempotency identity and a first-class attempt history.
2. **Plan item ordering**: this design preserves the submitted selection order with a `position` column. The current implementation sorts IDs; confirm that deterministic submitted order is desired, or explicitly choose canonical sorted order.
3. **Worker HTTP adapter**: confirm whether P1 should expose the authenticated internal HTTP claim/heartbeat endpoints immediately, or first deliver the same contract as an in-process service and add HTTP in the same WP-14 slice after auth review.
4. **Lease/retry defaults**: choose initial lease duration, heartbeat interval and maximum attempts. These must be configuration, not hidden constants.
5. **Test database isolation**: CI already provisions a disposable PostgreSQL service per job. The implementation must adapt the current autouse fixture and make local integration-test database selection explicit; never point tests at a developer/stable database.

No code or database changes are authorized by this draft until these review points are accepted.

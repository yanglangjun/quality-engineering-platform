# QEP Architecture Modernization — Work Package Breakdown

> **Persistence decisions (2027-01-01):** Governed by [ADR-004](ADR-004-no-historical-data-migration.md), [ADR-005](ADR-005-p1-persistence-implementation-decisions.md) and [Persistence Architecture](PERSISTENCE_ARCHITECTURE.md). No historical SQLite/JSON/JSONL business records are imported. P1 uses SQLAlchemy Core and a PostgreSQL-backed task queue, and delivers the complete `TestScenario → TestCase → RegressionPlan → ExecutionTask → Worker Claim` persistence slice. Legacy data remains untouched as reference.

> Parent roadmap: [Integrated Architecture Implementation Roadmap](IMPLEMENTATION_ROADMAP_AND_DOMAIN_DECISIONS.md)
> Baseline SHA: `461a2863474d47c9ba4788a8e1ad90f6279210b3`
> Status: Ready for staged implementation
> Work on: `main` only

This backlog turns the adopted roadmap into dependency-aware, independently verifiable work packages. IDs are stable planning identifiers; they are not GitHub issue numbers.

## Delivery rules

- One coherent work package or tightly coupled vertical slice per implementation commit/batch.
- Record the full target SHA in its acceptance contract.
- ChatGPT implements and commits directly to `main`.
- Claude Code runs read-only `/verify-commit <SHA>`; it does not edit, stage, commit or push.
- GitHub Actions handles deterministic checks.
- The repository owner makes final acceptance and all stable-environment promotion decisions.
- Frontend visual/interaction acceptance is performed by the repository owner.
- No task may modify the stable QEP service, its PostgreSQL/SQLite data, containers, ports or external RuoYi environment.

## Dependency overview

```text
WP-00 Baseline audit and decisions
  +--> WP-10 PostgreSQL foundation and schema migrations
  |      +--> WP-11 Legacy persistence boundary and retirement assessment
  |              +--> WP-14 P1 test-asset-to-worker-claim persistence vertical slice
  |                      +--> WP-20 System Testing backend vertical slice
  |                              +--> WP-30 Acceptance Testing backend slice
  |                                      +--> WP-40 Evidence/diagnostic workbench
  |                                              +--> WP-50 Worker/Runtime expansion
  |
  +--> WP-12 Frontend scaffold and design system
         +--> WP-13 API client and application shell
                 +--> WP-21 System Testing frontend
                         +--> WP-31 Acceptance frontend
                                 +--> WP-41 Evidence/findings frontend
                                         +--> WP-60 Legacy UI retirement

WP-20 and WP-21 must converge as one accepted System Testing vertical slice.
WP-30 and WP-31 must converge as one accepted Acceptance Testing vertical slice.
```

## WP-00 — Baseline audit and architecture decisions

**Purpose:** remove unknowns and freeze the minimum contracts before runtime changes.

Tasks:
- Confirm main SHA, existing CI, current test profiles and acceptance tooling.
- Inventory persistence call sites and legacy-store dependencies to plan replacement and safe retirement; do not prepare historical data export/import.
- Trace persistence reads/writes, task/run transactions, idempotency, event ordering and recovery.
- Inspect all current API routes and map reusable backend services to API contracts.
- Confirm qe-monitor's externally documented inbox/source/sandbox contract; do not infer unreadable internals.
- Record the actual AEW technology baseline and dependency distinctions.
- Confirm the adopted SQLAlchemy 2.x Core + Alembic + psycopg 3 toolchain and record implementation boundaries in ADR-003/ADR-005.
- Define the first System Testing vertical slice and its API/evidence contract.

Acceptance:
- Code-backed inventory and ownership map are committed.
- Database toolchain ADR is accepted.
- First-slice request/response/status/evidence contract is explicit.
- No application runtime, database, container or stable deployment has been modified.

## WP-10 — PostgreSQL foundation

**Purpose:** make PostgreSQL the new authoritative platform persistence boundary and provide the repository/transaction foundation used by the first vertical slice.

Tasks:
- Add independent PostgreSQL service configuration for development and isolated CI.
- Add connection settings, connection lifecycle, health/readiness and safe startup failure behavior.
- Add schema migration framework and initial baseline migration.
- Define SQLAlchemy Core repositories, connection/session lifecycle and explicit Unit-of-Work/transaction boundaries; do not introduce ORM.
- Add isolated PostgreSQL test database fixtures and migration smoke tests.
- Add backup/restore operational scripts/documentation without targeting stable data.

Acceptance:
- Fresh PostgreSQL can be provisioned independently.
- Backend migrations run from an empty database and upgrade deterministically.
- SQLAlchemy Core repositories and explicit transaction boundaries are covered by PostgreSQL integration tests.
- Backend health/readiness distinguishes unavailable database from application readiness.
- No SQLite or JSON production data has been deleted or rewritten.

## WP-11 — Legacy persistence boundary and retirement assessment

**Purpose:** ensure the new product workflows do not depend on legacy SQLite/JSON/JSONL repositories, without importing or deleting historical records.

Tasks:
- Map each legacy repository to its intended new domain owner and API/workflow.
- Identify runtime call sites that still read or write legacy stores.
- Define the minimum new aggregate contracts and transaction invariants needed to replace those call sites.
- Keep legacy SQLite/JSON/JSONL files and importer tooling untouched and out of the new-system startup path.
- Remove or disable a legacy runtime path only in the same accepted slice that provides its replacement and proves there are no remaining call sites.
- Do not create bulk export/import scripts, migration manifests, ID mapping or historical reconciliation jobs.

Acceptance:
- The fresh-install application starts without legacy workspace stores.
- New product workflows use PostgreSQL as the sole authoritative store for their formal business records.
- No dual-write exists between PostgreSQL and JSON/JSONL for the same aggregate.
- Legacy data has not been imported, reset, deleted or modified.
- Each legacy path has an explicit keep-as-reference, replace, or later-retire disposition.

## WP-14 — P1 test-asset-to-worker-claim persistence vertical slice

**Purpose:** prove the PostgreSQL persistence foundation through the first complete backend business workflow, from reusable test assets to durable task ownership by a Worker.

**Approved decisions:** SQLAlchemy Core; PostgreSQL-backed task queue; no Redis/RabbitMQ in P1. See [ADR-005](ADR-005-p1-persistence-implementation-decisions.md).

**Vertical path:** `TestScenario → TestCase → RegressionPlan → ExecutionTask → Worker Claim`.

Tasks:
- Implement project-scoped TestScenario and TestCase relational persistence, validation and lifecycle.
- Implement RegressionPlan and ordered RegressionPlanItem membership with foreign keys, uniqueness and deterministic ordering.
- Keep identity, ownership, status and relationships relational; use JSONB only for bounded, versioned nested definitions/configuration.
- Implement ExecutionTask, ExecutionAttempt and append-only ExecutionTaskEvent records.
- Bind each task to an immutable plan/revision/configuration snapshot.
- Persist task creation, idempotency reservation, initial event and snapshot in one transaction.
- Implement worker registration/identity sufficient for claim, and claim eligible tasks with PostgreSQL `FOR UPDATE SKIP LOCKED`.
- Persist lease expiry and monotonically increasing lease epoch/fencing token; define heartbeat, expiry, reclaim, retry limits and terminal transitions.
- Reject task/attempt writes from stale lease epochs.
- Keep claim transactions short; execute no external process while holding database locks.
- Add API contracts for scenario/case/plan creation and reading, task submission and Worker claim.
- Add deterministic PostgreSQL integration tests for rollback, duplicate idempotency keys, concurrent claims, lease heartbeat/expiry/reclaim, stale-worker fencing and abandoned-claim recovery.

Acceptance:
- A fresh PostgreSQL database initializes entirely through Alembic migrations.
- The complete vertical path can be exercised through backend APIs and a lightweight test Worker without running arbitrary user workloads.
- Task, attempt, idempotency and required event writes obey the documented transaction boundaries.
- Concurrent Workers cannot both own the same active task claim.
- Expired claims can be safely reclaimed; stale lease epochs cannot mutate the current attempt or publish terminal results.
- No Redis/RabbitMQ, historical data import, destructive database reset, full executor, Docker runtime, artifact pipeline, findings/repair workflow, frontend journey or qe-monitor protocol redesign is introduced by this work package.

## WP-12 — Independent frontend scaffold

**Purpose:** establish the new frontend application under `frontend/`.

Tasks:
- Create React 19 + TypeScript 5.8 + Vite 6 + React Router 7 project.
- Pin dependencies and commit the lockfile.
- Add the agreed TanStack Query and shadcn/ui/Tailwind foundation when needed; add Vitest and Playwright test infrastructure.
- Define app bootstrap, route composition, global styles/tokens and accessible shell.
- Add independent dev/build/type-check/test scripts.
- Add CI frontend validation without coupling it to backend packaging.

Acceptance:
- `frontend/` installs and builds independently.
- Type checking and starter unit test pass.
- No code has been copied from AEW beyond approved conventions/configuration patterns.
- No legacy backend/web code is deleted or extended.

## WP-13 — Frontend API client and application shell

**Purpose:** connect the independent frontend to verified backend contracts.

Tasks:
- Implement typed API client, error normalization and query cache.
- Add configurable Vite `/api` proxy for local development.
- Add application shell, navigation, project selection and health/unavailable states.
- Keep API DTOs separate from presentation models.
- Add mock-free API integration tests against isolated backend fixtures.

Acceptance:
- Frontend loads real project data from the backend API.
- Unavailable backend, invalid input and conflict states are visible.
- No browser-to-PostgreSQL, browser-to-Docker or privileged Worker access exists.

## WP-20 — System Testing backend domain slice

**Purpose:** create the first product-grade System Testing flow.

Tasks:
- Add minimal Commit/ChangeSet and System Testing campaign/task scope.
- Bind project + full SHA + selected approved scenario/check.
- Enforce repository identity and exact HEAD validation before execution.
- Delegate source/sandbox preparation to qe-monitor through its approved contract.
- Execute through the existing controlled execution foundation and temporary runner.
- Persist actual execution status, case outcomes, observations, evidence, findings and evaluation.
- Keep deterministic facts separate from AI hypotheses and human decisions.

Acceptance:
- Exact-SHA task lifecycle is durable and recoverable.
- No task can run against a mismatched HEAD.
- A real backend check produces persisted result/evidence/report.
- Temporary runner cleanup is bounded; persistent Project Sandbox is retained.
- Existing QEP stable runtime remains untouched.

## WP-21 — System Testing frontend slice

**Purpose:** deliver the System Testing user journey in React.

Tasks:
- Project/Commit selection and SHA visibility.
- Select approved check/scenario and start task.
- Display queued/running/blocked/finished lifecycle.
- Display test outcome, evidence links, findings and system report.
- Distinguish execution failure, assertion failure, infrastructure block and unverified scope.

Acceptance:
- Full browser journey uses real API and isolated test data.
- Refresh/reopen preserves task/report identity.
- Repository owner manually accepts visual hierarchy and interactions.

## WP-30 — Acceptance Testing backend domain slice

**Purpose:** model Feature acceptance separately from system checks.

Tasks:
- Add Feature and versioned AcceptanceCriterion.
- Add multi-step BusinessScenario/ScenarioStep contracts.
- Define criterion evaluation and evidence linkage.
- Link Commit/ChangeSet to one or more Features.
- Add append-only human UAT/acceptance decision record.
- Keep automated execution result separate from acceptance evaluation and human sign-off.

Acceptance:
- Feature criteria can be evaluated from actual scenario evidence.
- Incomplete, blocked and unverified criteria remain explicit.
- Human decision is attributable, append-only and auditable.

## WP-31 — Acceptance Testing frontend slice

Tasks:
- Feature list/detail and linked Commit/ChangeSet.
- Acceptance Criteria authoring/review.
- Business Scenario steps and expected outcomes.
- Criterion-level evidence and evaluation.
- Human UAT decision capture with required rationale.

Acceptance:
- Feature acceptance workflow is complete against real APIs.
- UI never marks a Feature accepted solely because an HTTP request returned 2xx.
- Manual browser acceptance passes.

## WP-40 — Evidence and diagnostic foundation

Tasks:
- Formalize Observation/Evidence schemas and provenance.
- Add selected runtime observation adapters with bounded redaction.
- Add SystemFinding lifecycle and evidence navigation.
- Add quality reports, timeline and diagnostic summaries.
- Keep AI diagnosis as a hypothesis with explicit supporting evidence.

Acceptance:
- Every conclusion is traceable to source evidence.
- Original evidence is immutable or superseded through explicit versioned records.
- Artifact bytes remain outside PostgreSQL by default.

## WP-41 — Evidence and findings frontend

Tasks:
- Evidence viewer and artifact download boundary.
- Finding list/detail/timeline and source links.
- System-quality report and diagnostic view.
- AI hypothesis vs deterministic observation vs human decision presentation.

Acceptance:
- Evidence ownership and access are checked by backend APIs.
- Large artifacts are streamed from controlled backend endpoints.
- Visual/interaction review passes.

## WP-50 — Worker and Runtime expansion

Tasks:
- Define Worker registration, heartbeat, health, labels/capabilities and executor capacity.
- Define task claim/lease, heartbeat, cancellation, timeout and recovery.
- Introduce Runtime Provider interface with Docker as first provider.
- Keep qe-monitor source/sandbox duties distinct from Worker runtime duties.
- Add per-repository serialization and resource limits.
- Implement constrained privileged operations and audit; no arbitrary task-supplied shell/docker commands.
- Validate single-node mode before multi-node scheduling.

Acceptance:
- Worker executes only authorized, validated tasks for exact SHA.
- Restart/recovery and duplicate delivery are safe.
- Stable QEP is isolated from the execution sandbox.
- Multi-node support is optional and does not break local single-node mode.

## WP-60 — Legacy UI retirement

Tasks:
- Reconcile all legacy screens/routes against accepted React workflows.
- Remove HTML/JS UI and obsolete route wiring only after explicit scope review.
- Retain backend APIs and domain services independent of the old UI.

Acceptance:
- React is the only supported product UI.
- No accepted backend workflow regresses.
- Legacy removal is separately verified and accepted.

## Current execution status

| Work package | Status | Evidence / next action |
|---|---|---|
| WP-00 | Architecture inventory complete; qe-monitor contract remains scoped separately | Code-backed inventory and ADR-003/ADR-004/ADR-005 are committed. The P1 persistence decisions and first backend vertical slice are now explicit. qe-monitor contract details are required only before the later integration slice. |
| WP-10 | Foundation established; P1 completion pending | PostgreSQL engine/metadata/Alembic foundation is committed; Project Registry reads/writes use PostgreSQL; startup fails closed when PostgreSQL or the schema is unavailable; Project Registry tests run against isolated PostgreSQL. SQLAlchemy Core is the adopted data-access style. Next: verify empty-database initialization and complete the shared repository/transaction pattern as part of WP-14. |
| WP-12 | Scaffold started | React/TypeScript/Vite/React Router application exists under `frontend/`; its independent typecheck/build job passed in GitHub Actions #52979745855. The lockfile and Vitest/Playwright foundation remain outstanding. Next: establish deterministic dependency locking and add frontend tests. |
| WP-11 | Re-scoped | Legacy persistence boundary assessment only. No historical SQLite/JSON/JSONL records will be imported. Keep legacy stores untouched; retire a runtime path only with an accepted replacement and proof of no remaining call sites. |
| WP-14 | Approved; not started | First P1 persistence vertical slice: Scenario → Case → RegressionPlan → ExecutionTask → Worker Claim, using SQLAlchemy Core and PostgreSQL queue semantics. |\n| WP-13 | Not started | Begins after WP-12 scaffold and verified backend API contract. |
| WP-20 / WP-21 | Not started | System Testing product workflow follows the accepted P1 persistence/Worker-claim foundation. |

## Current execution queue

1. Complete WP-14 in dependency order: SQLAlchemy Core repository/transaction pattern, Scenario/Case/RegressionPlan persistence, then durable ExecutionTask and Worker Claim.
2. Prove empty-database Alembic initialization and deterministic PostgreSQL integration tests, including rollback, idempotency, concurrent claims, lease recovery and stale-worker fencing.
3. Keep the existing frontend scaffold work (WP-12) moving independently; it does not block the backend P1 persistence slice.
4. After WP-14 acceptance, proceed to the real System Testing execution/evidence workflow (WP-20) and its React journey (WP-21).
5. Define qe-monitor integration only when the later workflow requires it and only from its verified external contract.
6. Continue in dependency order; do not import legacy data or modify stable services/databases/workspaces.

# QEP Integrated Architecture Implementation Roadmap

> Status: Adopted implementation baseline
> Date: 2026-12-31
> Repository: `yanglangjun/quality-engineering-platform`
> Current baseline: `461a2863474d47c9ba4788a8e1ad90f6279210b3`
> Decision owner: repository owner
> Implementation owner: ChatGPT (repository maintainer)
> Independent verifier: Claude Code via `/verify-commit <SHA>`

> **Persistence decision amendment (2027-01-01):** This roadmap is governed by [ADR-004](ADR-004-no-historical-data-migration.md) and [QEP Persistence Architecture](PERSISTENCE_ARCHITECTURE.md). QEP will not migrate historical SQLite, JSON or JSONL business records. The PostgreSQL foundation is rebuilt from an empty business database. Validated domain rules and transaction/recovery invariants are retained and redesigned; legacy data/code remain untouched as reference until separately reviewed. Any older migration wording below is superseded by this amendment.

## 1. Purpose

This document supersedes the previous strictly serial Stage 2–4 plan where PostgreSQL migration, completion of the legacy HTML UI, and the independent React frontend were separate sequential stages. The repository owner has decided to coordinate the following changes as one integrated architecture modernization:

1. Evolve QEP into a Commit-Driven Quality Engineering platform with separate System Testing and Acceptance Testing domains.
2. Establish a standalone React frontend in this repository's `frontend/` directory.
3. Rebuild the persistence architecture around independently deployed PostgreSQL, without importing historical business records; retain filesystem/object storage for large evidence artifacts and external workspaces for source repositories.
4. Preserve filesystem storage for large evidence artifacts and external workspaces for source repositories.
5. Gradually establish the control-plane / execution-plane boundary and pluggable Runtime Providers without premature microservice decomposition.
6. Preserve the existing stable-environment, exact-Commit-SHA, persistent-sandbox and human-promotion guardrails.

This is an integrated modernization program, not a big-bang rewrite. Each work package is delivered and accepted against an exact Commit SHA. The stable QEP deployment is not modified by this document or by development work in an isolated environment.

## 2. Product direction

QEP is a **Commit-Driven Quality Engineering** platform.

- **Commit** is the immutable change trigger and traceability unit.
- **ChangeSet** represents the understood scope of a commit or a selected group of commits.
- **Feature** is the business/product acceptance unit.
- **AcceptanceCriterion (AC)** states a verifiable condition for a Feature.
- **TestScenario** is an executable scenario and may contain multiple ordered steps.
- **Execution** records what actually ran.
- **Observation / Evidence** records what was observed and the source/provenance of that observation.
- **SystemFinding** represents an evidence-backed technical problem or diagnostic lead.
- **Evaluation** records a purpose-specific quality assessment.
- **HumanDecision** records explicit human review or acceptance.

Two first-class testing domains are defined by purpose, not by implementation technology or a mandatory sequence:

### 2.1 System Testing

System Testing evaluates technical/system behavior and produces evidence useful for detecting, localizing and explaining technical problems. Depending on project risk and capability, it may include environment/readiness checks, functional and integration tests (including SIT), API/protocol checks, regression, failure handling/resilience, data consistency, performance, security and compatibility checks.

SIT is an important integration-testing activity within System Testing; it is not a synonym for the entire System Testing domain.

### 2.2 Acceptance Testing

Acceptance Testing evaluates whether a Feature satisfies its agreed Acceptance Criteria and business/product scenarios. It assesses business outcomes and invariants, not merely transport-level success.

Automated Acceptance Testing supports, but does not replace, business/user-led UAT or an authorized human sign-off. A test execution result, an acceptance evaluation and a human acceptance decision remain distinct records.

### 2.3 Shared execution, separate evaluation

The two domains may share scenarios, execution infrastructure, workers, adapters and raw evidence. They must retain distinct purposes, criteria, evaluation rules, reports and conclusions. A single execution may support both domains only when each evaluation explicitly identifies its own scope and evidence.

API endpoints, source scanners, database queries, message brokers, logs, traces, HTTP observations and test commands are supporting adapters/evidence sources. They are not the top-level product identity. Exhaustive API discovery, mandatory OpenAPI import and mandatory source scanning are not prerequisites for a scenario.

## 3. Target architecture and ownership

The initial deployment remains a **modular monolith** for the QEP backend plus an independently built frontend and an independently operated PostgreSQL service. Logical boundaries are established before any service extraction.

### 3.1 Frontend

- The official QEP frontend lives at repository root `frontend/`.
- Technology and engineering conventions are based on the AI Engineering Workspace repository: React 19, TypeScript 5.8, Vite 6 and React Router 7. Its architecture document additionally defines TanStack Query, shadcn/ui + Tailwind CSS, Vitest and Playwright as the approved frontend foundation; Zustand is optional only for a demonstrated cross-route client-state need.
- The exact dependency versions must be pinned and validated when the frontend scaffold is created; do not assume every architecture-document dependency is already installed in the current AEW package.
- The frontend communicates with QEP through documented backend APIs only. It must not access PostgreSQL, filesystem paths, source repositories, Docker or Worker internals directly.
- Frontend modules present System Testing, Acceptance Testing, projects/commits, execution status, evidence, findings and reports.
- Frontend validation is separate from backend validation. Browser interaction, visual quality and usability require repository-owner manual acceptance.
- `backend/quality-engine/src/api_discovery/web/static/index.html` and the existing `web/server.py` UI routes are legacy implementation/reference material. Do not add new product workflows to the legacy UI. Do not delete it in this modernization's early stages. Retire it only after the React workflows have been migrated, verified and accepted.

### 3.2 Backend and API

- `backend/quality-engine/` remains the owner of QEP domain logic, API contracts, persistence, execution orchestration and quality governance.
- Backend APIs own canonical business rules, validation, authorization, lifecycle transitions and persisted truth.
- Frontend API clients and view models are adapters; they do not duplicate business rules.
- Actor identity must be attributable. Do not hardcode a universal `local-user` as the long-term actor identity.
- Authentication/access protection must match the actual single-user/local or trusted-network deployment boundary. Full SaaS multi-tenancy and enterprise RBAC are not prerequisites for the first product slice.

### 3.3 PostgreSQL persistence

- PostgreSQL becomes the authoritative platform business database, independently deployed and independently backed up/restored.
- The backend connects through configuration; database credentials never enter browser bundles, Git, task payloads or logs.
- Use relational columns, constraints and foreign keys for identity, scope, lifecycle, relationships, concurrency, idempotency and queryable state.
- Use JSONB only for bounded, versioned nested payloads, not as a replacement for domain modeling.
- Preserve filesystem storage for JUnit XML, logs, screenshots, attachments and other large artifacts. PostgreSQL stores their metadata, hashes, sizes, ownership and storage keys.
- Source checkouts, Git credentials, provider secrets and external process/container state remain outside ordinary PostgreSQL payloads.
- Do not migrate historical SQLite, JSON or JSONL business records. Design new aggregates and persistence contracts from current product responsibilities; initialize from an empty PostgreSQL database.
- The adopted target and data boundaries are specified in `docs/architecture/PERSISTENCE_ARCHITECTURE.md` and `docs/STORAGE_MIGRATION_BASELINE.md`; ADR-004 supersedes prior historical-data migration requirements.

### 3.4 Execution plane

- QEP is the control plane: projects, commits, Features, criteria, plans, tasks, scheduling, quality evaluation, reports and governance.
- qe-monitor owns the approved source acquisition and long-lived Project Sandbox lifecycle under its restricted identity and contracts.
- A Worker owns its node-local source checkout, Runtime resources and execution of approved work.
- A Runtime Provider abstracts a concrete execution backend. Docker is the first provider; Kubernetes or another runtime is a future provider, not a current deployment requirement.
- Long-lived Project Sandbox resources are distinct from temporary Test Runner containers. Project Sandboxes are not automatically destroyed. Temporary runners may be cleaned up according to their bounded task lifecycle.
- Workers must not accept arbitrary Shell, Docker or Compose commands from task payloads. Operations are constrained, validated, attributable and audited.
- Single-node execution remains valid. Multi-node scheduling is implemented only after the local execution contract is reliable.

## 4. Binding architecture decisions

| ID | Decision | Consequence |
|---|---|---|
| QEP-DEC-001 | Modular monolith first | Establish module contracts; do not split services prematurely |
| QEP-DEC-002 | React frontend under `frontend/` in this repository | No new product UI in `backend/web`; legacy UI is frozen as reference until migration acceptance |
| QEP-DEC-003 | PostgreSQL is the authoritative platform business database | Rebuild the persistence model from an empty database; do not import historical business records; keep large artifacts/files and external workspaces outside DB |
| QEP-DEC-004 | System Testing and Acceptance Testing are separate quality domains | Separate purpose, scope, evaluation and reports even when execution is shared |
| QEP-DEC-005 | Full Commit SHA is mandatory for change-bound execution | Validate repository identity and checked-out HEAD before execution |
| QEP-DEC-006 | qe-monitor owns source acquisition and persistent sandbox lifecycle | QEP does not take over arbitrary source/Docker operations |
| QEP-DEC-007 | Runtime Provider boundary | Docker first; no mandatory Kubernetes or distributed fleet |
| QEP-DEC-008 | Stable deployment promotion is manual | CI/Claude acceptance is evidence, never an automatic production upgrade |
| QEP-DEC-009 | Facts, deterministic conclusions, AI hypotheses and human decisions remain distinct | No AI narrative may fabricate or overwrite authoritative evidence |

## 5. Integrated delivery stages

Stages are ordered by dependency. Frontend foundation and PostgreSQL foundation may progress as coordinated workstreams after Stage 0, but a user-facing vertical slice must not depend on unverified API or data contracts.

### Stage 0 — Baseline and implementation design

**Objective:** close the remaining code-backed unknowns before changing runtime code.

Work:
- Reconfirm the exact main SHA and inspect the latest implementation, existing tests, CI workflow and current architecture documents.
- Inventory current persistence call sites and dependencies to define replacement scope and safe legacy retirement; do not build a historical data migration inventory.
- Map current business capabilities and transaction/idempotency/recovery invariants that must be re-established in the new model.
- Inspect the current QEP API routes and identify which workflows can be exposed through stable APIs without relying on legacy HTML.
- Confirm the qe-monitor source/sandbox contract and the Worker/Runtime boundary; do not infer unavailable qe-monitor internals.
- Confirm the actual AEW React/TypeScript/Vite/Router baseline and frontend conventions.
- Decide the PostgreSQL persistence/migration toolchain and document it in an ADR.
- Define the first domain-model contract and API compatibility policy.

**Exit:** reviewed inventory, approved database/tooling ADR, frontend architecture baseline, first-slice API contract and task dependency map. No stable environment changes.

### Stage 1 — Persistence and frontend foundations

Two coordinated workstreams:

**1A. PostgreSQL foundation**
- Add PostgreSQL connection configuration and health/readiness behavior.
- Add versioned schema migrations and deterministic test-database provisioning.
- Establish repository/unit-of-work boundaries for relational data.
- Implement the new Project/Commit and business-domain persistence contracts in bounded vertical slices; do not import legacy records.
- Preserve validated business semantics—ownership, event meaning, task/run lifecycle, idempotency and evidence provenance—without preserving legacy IDs or storage layouts.
- Add fresh-install, transaction, failure-recovery, artifact reconciliation and backup/restore verification.
- Keep legacy SQLite/JSON/JSONL data and code untouched as read-only reference during transition; no import or cutover is planned.

**1B. Independent frontend**
- Create `frontend/` with React + TypeScript + Vite + React Router.
- Add the agreed server-state, component/design-system and test foundations when required by the first UI slice.
- Establish application shell, route composition, API client, typed transport contracts, error handling and loading/empty/blocked states.
- Add a backend API proxy for local development without forwarding privileged credentials to the browser.
- Add independent frontend build/type-check/unit-test/browser-test commands and CI coverage.
- Do not implement speculative screens for endpoints that have not been verified.

**Exit:** PostgreSQL schema initializes from an empty database; backend startup and core tests do not depend on legacy workspace stores; frontend builds independently and connects to a verified health/project API; no stable QEP/database cutover.

### Stage 2 — Core quality domain and System Testing vertical slice

- Introduce the minimum required Commit/ChangeSet, SystemTestCampaign or equivalent task scope, Scenario, Execution, Observation/Evidence, SystemFinding and Evaluation contracts.
- Avoid creating speculative tables for all future concepts; implement the minimum domain slice and evolve incrementally.
- Require project identity and full Commit SHA; verify source checkout HEAD before execution.
- Use qe-monitor for approved source/sandbox preparation and a Worker/Runtime Provider for execution.
- First slice: start a System Testing task for an approved project + exact SHA + selected deterministic backend check; persist lifecycle; execute in an isolated sandbox using a temporary runner; parse real results; persist evidence/findings/evaluation; display the report in the React frontend.
- Keep TestScenario/TestCase assets reusable and preserve the existing deterministic execution/parser/reconciliation foundation where suitable.

**Exit:** one complete exact-SHA System Testing journey from frontend action to persisted, evidence-backed report; backend and frontend automated tests pass; independent read-only acceptance passes.

### Stage 3 — Acceptance Testing vertical slice

- Introduce Feature, AcceptanceCriterion, BusinessScenario and purpose-specific AcceptanceEvaluation.
- Support multi-step scenarios and explicit expected business outcomes/invariants.
- Link Features to Commits/ChangeSets without assuming one-to-one relationships.
- Preserve scenario execution evidence and distinguish execution outcome from criterion evaluation.
- Add human UAT/acceptance decision records with actor, timestamp, scope and rationale.
- Present Feature progress, criterion coverage, blocked/unverified criteria and human decisions in the frontend.

**Exit:** a Feature can be evaluated against explicit criteria using real scenario execution and evidence; human sign-off remains explicit and auditable.

### Stage 4 — Evidence and diagnostic workbench

- Formalize evidence classes and provenance: raw observations, deterministic test results, parser/reconciliation facts, AI hypotheses and human decisions.
- Add selected runtime observation adapters (initially HTTP where justified), correlation IDs and bounded payload redaction.
- Add System Finding lifecycle, diagnostic evidence navigation, quality reports and revision timeline.
- Do not infer a missing endpoint or defect merely because a scenario did not observe it.
- Keep large evidence bytes in filesystem/object storage; PostgreSQL stores indexed metadata and integrity hashes.

**Exit:** every displayed conclusion links to its supporting evidence and provenance; AI hypotheses cannot overwrite deterministic facts or human decisions.

### Stage 5 — Worker and Runtime expansion

- Stabilize Worker registration/heartbeat/capability/health contracts.
- Add resource-aware scheduling and per-repository serialization.
- Implement Docker Runtime Provider through a constrained interface.
- Add multi-node execution only after single-node recovery, ownership, isolation and audit invariants pass.
- Consider SSH no-Agent and active Worker Agent connection modes as distinct transport adapters.
- Kubernetes remains an optional future Runtime Provider.

**Exit:** tasks can execute on an eligible Worker with attributable ownership, controlled resources, exact-SHA checkout and recoverable state; local single-node mode remains supported.

### Stage 6 — Legacy frontend retirement

- Confirm every required legacy workflow has a corresponding accepted React workflow or an explicitly removed scope.
- Confirm API and backend behavior no longer depend on HTML-specific coupling.
- Retire legacy static UI and obsolete routes in a separate, reviewed change.
- Preserve useful reference documentation and tests where they remain relevant.

**Exit:** React frontend is the only supported product UI; legacy code is removed only with explicit acceptance and no regression to backend API behavior.

### Stages 7–9 — Long-term quality growth

- Quality Experience: capture normalized, evidence-backed engineering experience.
- Quality Knowledge: validate, version, scope, publish and monitor reusable knowledge.
- Quality Intelligence: independently evaluate agents, tools, test strategies and outcomes.
- Controlled self-evolution: guarded experiments, approval, canary rollout, monitoring and rollback.

These are long-term stages. They do not block the initial PostgreSQL/frontend/System Testing/Acceptance Testing modernization and must not be implemented speculatively during the foundation stages.

## 6. Persistence and release guardrails

1. Do not import historical QEP business records from SQLite, JSON or JSONL into the next-generation persistence model.
2. A fresh PostgreSQL database must initialize from versioned Alembic migrations without legacy workspace files.
3. Do not automatically run legacy importers during application startup, tests or deployment.
4. Preserve validated business rules and invariants through redesigned domain models and tests; do not preserve legacy storage layouts merely for compatibility.
5. PostgreSQL is the sole authoritative store for formal QEP business records. No indefinite dual-write or JSON/JSONL parallel source of truth.
6. Keep source repositories, Git credentials, API secrets, external runtime state and large artifact bytes outside ordinary PostgreSQL payloads.
7. Design coordinated PostgreSQL and artifact-store backup/restore; test restore in an isolated environment.
8. Do not reset, truncate, delete or modify existing local/stable databases, workspace data or legacy archives without a separately approved operation.
9. Keep the stable deployment and its database untouched throughout development and isolated acceptance.
10. Stable cutover/promotion is a separate manually authorized operation after exact-SHA CI, independent acceptance, verified backup and recovery readiness.
11. Automated tests or Claude PASS do not authorize deployment or promotion.

## 7. Existing capability disposition

| Existing capability | Disposition |
|---|---|
| Java/Python source scanners and source Evidence | Retain as optional technical-context providers; do not delete |
| Revision snapshots and diff | Retain and evolve as Commit/ChangeSet impact input |
| AI risk analysis/proposals | Retain as bounded planning/diagnostic assistance |
| TestScenario/TestCase | Retain; evolve for multi-step scenarios and two testing purposes |
| ExecutionTask / DurableRegressionExecutionService | Retain task persistence/recovery concepts; reconcile with new domain task contracts |
| Executor / DockerExecutor | Retain as temporary Test Runner foundation |
| JUnit parser / result reconciliation | Retain as deterministic result ingestion |
| VerificationRun / result / artifact records | Re-establish required lifecycle semantics in new aggregates; do not import historical records |
| Finding / QualityGate / RepairTask | Retain and extend into System Finding and purpose-specific evaluations |
| `backend/web` HTML/JS | Freeze as legacy/reference; no new product workflow; retire only at Stage 6 |
| SQLite Project Registry | Keep legacy data as reference; use the PostgreSQL Project Registry without historical import |
| JSON business repositories/events | Rebuild required behavior in PostgreSQL; no historical import or dual-write |
| Filesystem artifacts | Keep external; persist metadata for new artifacts and verify byte integrity |

## 8. Definition of done for every work package

- Exact scope and target Commit SHA are recorded.
- API/schema/data changes are documented and versioned.
- Deterministic backend tests and CI checks pass.
- Frontend changes pass type-check/build and relevant component/browser checks.
- Persistence changes include transaction, failure/recovery, fresh-install and artifact-reconciliation coverage.
- No secrets, user data or local workspace artifacts are committed.
- Independent Claude verification is read-only and runs `/verify-commit <SHA>` plus only the stage-specific checks not already covered by the verifier.
- Any visual/interaction acceptance is explicitly left for or completed by the repository owner.
- Stable deployment remains unchanged; promotion is manual.

## 9. Explicitly deferred

- Premature microservice decomposition.
- Mandatory Kubernetes, Kafka or a generic event bus.
- Full enterprise RBAC, billing and SaaS tenant administration.
- Exhaustive API inventory and mandatory OpenAPI for every project.
- Full browser automation as a prerequisite for System Testing.
- Automatic stable deployment or release promotion.
- Moving all logs/artifacts/source files into PostgreSQL.
- Implementing all Quality Experience/Knowledge/Intelligence concepts before evidence justifies them.

## 10. Reference documents

- [Product direction](../product/PRODUCT_DIRECTION_SYSTEM_AND_ACCEPTANCE_TESTING.md)
- [Commit-driven architecture](COMMIT_DRIVEN_QUALITY_ARCHITECTURE.md)
- [Quality domain and data architecture](QUALITY_DOMAIN_AND_DATA_ARCHITECTURE.md)
- [Storage migration baseline](../STORAGE_MIGRATION_BASELINE.md)
- [Frontend architecture](FRONTEND_ARCHITECTURE.md)
- [Implementation task breakdown](IMPLEMENTATION_TASK_BREAKDOWN.md)
- [Modernization baseline audit](BASELINE_AUDIT_2026-12-31.md)
- [PostgreSQL persistence tooling ADR](ADR-003-postgresql-persistence-tooling.md)
- [Stable and sandbox environment ADR](../decisions/ADR-002-stable-and-sandbox-environments.md)

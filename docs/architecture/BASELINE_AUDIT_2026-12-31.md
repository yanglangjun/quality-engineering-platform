# QEP Modernization Baseline Audit — 2026-12-31

> **Historical audit snapshot, not current architecture authority.** This audit records repository/code facts and recommendations as observed at the stated baseline. Its original recommendation to migrate historical SQLite and JSON/JSONL business records was superseded by the repository owner's later decision in [ADR-004](ADR-004-no-historical-data-migration.md). Preserve this file as historical evidence; do not execute its former migration recommendations. The current persistence contract is [Persistence Architecture](PERSISTENCE_ARCHITECTURE.md).

> Audited repository: `yanglangjun/quality-engineering-platform`
> Audited code baseline: `461a2863474d47c9ba4788a8e1ad90f6279210b3`
> Audit type: read-only GitHub source/document inspection
> Stable deployment, local WSL, Docker, PostgreSQL/SQLite runtime data and qe-monitor internals were not accessed or changed.

## 1. Repository and frontend baseline

- The repository default branch is `main`; audited HEAD is `461a2863474d47c9ba4788a8e1ad90f6279210b3`.
- Backend project: `backend/quality-engine/`, Python 3.11+ package, synchronous service/repository implementation.
- Current UI implementation is `backend/quality-engine/src/api_discovery/web/server.py` plus `web/static/index.html`.
- No root `frontend/` application exists at the audited baseline.
- The legacy web server combines HTTP API routes and static HTML delivery; the migration must separate API ownership from UI delivery without breaking accepted API contracts.
- Current backend package dependencies in `pyproject.toml` include Tree-sitter libraries and pytest as an optional development dependency. SQLAlchemy, Alembic and psycopg are not current dependencies.

## 2. AEW frontend reference inspection

Repository: [ai-engineering-workspace](https://github.com/yanglangjun/ai-engineering-workspace), default branch `main`.

Actual package versions/ranges observed in its `package.json`:
- React `^19.1.0`, React DOM `^19.1.0`;
- React Router DOM `^7.6.2`;
- TypeScript `~5.8.3`;
- Vite `^6.3.5`, `@vitejs/plugin-react` `^4.5.0`.

Its `doc/ARCHITECTURE.md` additionally defines TanStack Query, shadcn/ui + Tailwind CSS, Vitest and Playwright as the approved frontend architecture foundation, with Zustand only when justified. These are architecture-level recommendations and are not all currently listed in the AEW package manifest. QEP must validate and add dependencies deliberately rather than copy a package manifest blindly.

The AEW quickstart specifies Node.js 20.19+ or 22.12+ and npm 10+.

## 3. Current persistence inventory

### SQLite

The only verified SQLite platform store in the inspected current code is the Project Registry:
- Implementation: `backend/quality-engine/src/api_discovery/projects/service.py`.
- Uses Python standard-library `sqlite3`.
- Default configured path in `web/server.py`: `.workspace/platform/projects.sqlite3`, overridable by `QE_PROJECT_DATABASE`.
- Stores project identity, source path, technology metadata, repository URL, default branch and test branch.
- Schema evolution currently occurs through application-level table creation and additive column inspection/ALTER TABLE.

### JSON and JSONL business repositories

The existing data architecture inventory and source inspection identify project-scoped JSON/JSONL persistence for:
- quality snapshots, assets, relationships, diagnostics and diffs;
- AI analyses, proposals and review state;
- TestScenario/TestCase;
- RegressionPlan;
- ExecutionTask, immutable snapshots, idempotency and task recovery/event data;
- VerificationRun, ExecutionRecord, TestCaseResult, TestReport and ArtifactRecord metadata;
- quality-gate, Finding, repair and executor-resource lifecycle records/events.

Representative implementations:
- `versioning/json_repository.py`
- `ai_analysis/service.py` (`JsonAnalysisRepository`)
- `test_assets/repository.py`
- `verification/execution_tasks.py`
- `verification/repository.py`
- `verification/durable_execution.py`

Some repositories use atomic temporary-file replacement and single-host file locking. These validated guarantees must be preserved or deliberately strengthened in the redesigned domain model through PostgreSQL transactions, uniqueness constraints, optimistic concurrency and append-only event records. This is a behavior-preservation requirement, not a historical-data migration requirement.

### Filesystem and external state

- JUnit XML, logs, screenshots and other large artifact bytes remain filesystem artifacts; PostgreSQL stores metadata and integrity references.
- Git source repositories/worktrees remain external workspaces.
- Git credentials, API tokens and secrets remain in secure configuration/credential mechanisms.
- The external RuoYi fixture and its MySQL/Redis are not QEP platform storage and are excluded from migration.
- Runtime process/container state remains external and must be reconciled against the actual executor; a missing database record is not proof that a process/container is absent.

## 4. API and execution baseline

- `web/server.py` currently hosts both API routes and legacy static UI delivery.
- Existing API and service capabilities are broader than the current UI workflows. The frontend must be built against inspected, documented API contracts; do not invent endpoints to fit screens.
- Existing execution foundations include durable task state, verification runs/results, controlled executors, JUnit parsing/reconciliation and quality governance services.
- Current durable task and verification records are distinct state machines and must remain distinct in PostgreSQL.
- The first System Testing slice should reuse suitable deterministic execution/parser/evidence capabilities rather than replace them wholesale.
- The new product domains (Commit/ChangeSet/Feature/AC/SystemFinding/Observation/Evaluation/HumanDecision) are not fully represented as first-class domain models today.

## 5. qe-monitor and stable environment boundary

This audit did not inspect qe-monitor private implementation, execute commands in WSL, inspect local runtime files, connect to Docker, or access the stable deployment. The design must therefore rely only on the documented/shared contracts and user-approved operating rules.

Binding constraints:
- qe-monitor owns approved source acquisition and long-lived Project Sandbox lifecycle.
- Worker/Runtime owns node-local runtime resources and approved execution.
- Persistent Project Sandbox resources are not automatically destroyed.
- Temporary Test Runner resources retain bounded cleanup behavior.
- Exact full Commit SHA is mandatory; checkout HEAD must be verified before execution.
- Same-repository source switch/restart/test operations are serialized.
- Stable QEP and its data are never used as the development test target.
- CI and independent acceptance do not authorize automatic stable promotion.

## 6. Decisions and follow-up

- Adopt the integrated roadmap and task breakdown.
- Adopt React frontend under `frontend/`; freeze legacy HTML UI as reference until accepted migration.
- Adopt PostgreSQL as the authoritative platform business database. Under the later ADR-004 decision, initialize the redesigned system from an empty database; do not import historical SQLite, JSON or JSONL business records.
- Adopt SQLAlchemy 2.x Core + Alembic + psycopg 3 through [ADR-003](ADR-003-postgresql-persistence-tooling.md).
- Keep large artifact bytes and external workspaces outside PostgreSQL.
- Continue with WP-10/WP-12 after this baseline; no runtime code or database has been modified in this audit.

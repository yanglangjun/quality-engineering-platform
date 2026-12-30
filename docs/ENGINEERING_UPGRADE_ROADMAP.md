# Engineering Upgrade Roadmap

## Objective

Upgrade the engineering foundation in four strictly serial stages while preserving the existing product behavior and avoiding parallel migrations.

## Stage 1 — Documentation and implementation baseline calibration

**Scope:** Markdown documentation only.

- Reconcile product and architecture documents with the current source tree.
- Publish the capability status vocabulary and implementation inventory.
- Map current browser workflows to backend capabilities and record product gaps.
- Inventory SQLite, JSON repositories, artifact files, runtime workspaces, and external dependencies.
- Publish the four-stage engineering sequence and unified verification expectations.

**Exit gate:** all relevant documentation agrees on the current repository shape, implemented capabilities, frontend gaps, storage boundaries, and next stage. Independent read-only acceptance passes on the exact documentation commit.

## Stage 2 — PostgreSQL storage architecture migration

**Scope:** backend persistence architecture only, unless an explicitly reviewed minimal infrastructure change is required.

- Define relational schemas, JSONB boundaries, indexes, constraints, event models, and migration tooling.
- Migrate project registry and JSON-backed repositories with stable IDs and provenance.
- Preserve concurrency, atomic state transitions, idempotency, audit history, and restart recovery.
- Keep artifact bytes and customer source workspaces outside PostgreSQL.
- Provide deterministic migration/reconciliation and backup/restore evidence.
- Do not start frontend gap closure or React migration during this stage.

**Exit gate:** all migrated records reconcile; persistence, concurrency, crash recovery, and relevant integration tests pass; independent read-only acceptance passes on the exact commit.

## Stage 3 — Complete the existing HTML/JavaScript frontend

**Scope:** close the user-facing gaps using the current Web server and static HTML/JS frontend.

- Complete test asset authoring and lifecycle workflows.
- Complete RegressionPlan-to-execution launch/control workflow.
- Add VerificationRun, TestCaseResult, TestReport, and Artifact browsing.
- Add quality gates/history, Finding lifecycle, RepairTask/fix-commit/regression workflow, and feedback/operations views.
- Ensure every primary action is connected to real backend behavior and handles failures, conflicts, authorization, and empty states.
- Do not introduce React or a separate Node frontend project in this stage.

**Exit gate:** agreed end-to-end browser workflows are usable against real persisted backend data; relevant API, backend, browser, security, and integration tests pass; independent read-only acceptance passes on the exact commit.

## Stage 4 — Independent React frontend

**Scope:** establish a separate root-level `frontend/` project using React + TypeScript + Vite.

- Create independent package/build/test/lint configuration.
- Establish typed API contracts, authentication/session boundary as applicable, routing, shared components, and error/loading patterns.
- Migrate the already-complete Stage 3 workflows in coherent batches.
- Preserve backend API semantics and user-visible behavior; avoid coupling frontend build/runtime into the Python package.
- Add production build and browser-level regression coverage.

**Exit gate:** React frontend builds and tests independently, all migrated workflows pass browser/API acceptance, and independent read-only verification passes on the exact commit.

## Serial execution rules

1. Work only on `main`; do not create or switch branches unless explicitly authorized.
2. Do not begin a later stage before the previous stage's independent acceptance passes.
3. Every stage ends on an exact commit SHA with CI evidence and an independent read-only acceptance report.
4. Independent verifier does not modify files, fix defects, stage, commit, or push.
5. If acceptance fails, return to the same stage, correct the issue through the implementation workflow, and re-verify; do not silently proceed.
6. Keep stage-specific scope boundaries explicit. A dependency discovered during a stage is documented and triaged, not used to start the next stage early.

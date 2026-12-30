# Implementation Baseline

> Baseline commit: `aa2276d08c78bf7ad15c2602b0811d678fa3ad4d` on `main` (reviewed 2026-12-30).
>
> Exact-SHA GitHub Actions workflow: [Quality Engine Tests #52682029411](https://github.com/yanglangjun/quality-engineering-platform/actions/runs/52682029411) — completed successfully. The run-level success is not a substitute for per-feature test coverage or independent acceptance evidence.

## 1. Status semantics

| Status | Meaning |
|---|---|
| Planned | Agreed future capability; no material implementation |
| Specified | Contract/design exists; implementation may be absent or partial |
| Implemented | Source/domain/service code exists |
| CI Verified | Relevant automated tests ran successfully for an identified SHA |
| Independently Accepted | Independent read-only verification passed for the exact SHA and scope |
| Productized | Complete user workflow is exposed, connected to real backend behavior, and operationally accepted |

These statuses are not interchangeable. A service may be Implemented while its Web workflow remains absent. A green CI run does not automatically mean Independently Accepted or Productized.

## 2. Functional implementation inventory

| Capability | Code-level state | Browser/API product state | Evidence qualification |
|---|---|---|---|
| Project registry, Git Clone, branch and metadata management | Implemented | Web connected | Current main CI green; latest independent stage acceptance not asserted here |
| Java Spring MVC API scanner | Implemented | Web connected through discovery workflow | Scanner tests and source fixture coverage exist |
| Java DTO scanner | Implemented | Web connected | DTO fields, validation/Jackson metadata and Evidence |
| D2 inherited schema projection and API/DTO relationships | Implemented | Web connected | Do not label Planned |
| D3 revisions, snapshots, semantic diff and impact | Implemented | Web connected | Do not label Planned |
| P3 AI risk analysis and test proposals | Implemented | Web connected, including review and conversion flow | AI output remains proposal, not execution outcome |
| P4 TestScenario/TestCase lifecycle and coverage | Implemented | Partial Web workflow | Full create/edit/author/review workbench remains a gap |
| Regression selection and RegressionPlan | Implemented | Web connected for selection/create/view | Execution orchestration is a separate capability |
| P5.1 LocalProcessExecutor | Implemented | Backend execution foundation | Trusted command only; not a sandbox |
| P5.2 DockerExecutor | Implemented | Backend execution foundation; launch remains disabled in current Web UI | At `d9bed08`, exact-SHA CI and focused independent Docker cleanup verification passed; see `PROJECT_CONTEXT.md` for evidence and remaining non-blocking timing observation |
| P5.3.1 run/result/artifact records and persistence | Implemented | No complete results workbench | Single-host JSON persistence |
| P5.3.2 approved-case workload and HTTP execution | Implemented | Launch workflow incomplete | Do not infer UI execution from backend capability |
| P5.3.3 JUnit parsing and reconciliation | Implemented | No complete result/report workflow | Bounded parser and validation |
| P5.3.4 RuoYi end-to-end execution | Implemented with later hardening | Launch disabled in current UI | Earlier end-to-end acceptance exists; latest main hardening has CI success but latest independent acceptance is not established in this review |
| P6 quality gates and quality history | Implemented in service/domain layer | No complete Web workflow | Do not describe as productized |
| P6 Finding lifecycle | Implemented in service/domain layer | No complete Web workflow | Audit/lifecycle services exist |
| P6 RepairTask, fix commit, regression verification | Implemented in service/domain layer | No complete Web workflow | Not a full defect-management subsystem |
| P6 repair feedback/operations analytics | Implemented in service/domain layer | No complete Web workflow | Read-only analysis capabilities |
| P6 CI quality-gate status CLI | Implemented | CLI, not Web UI | Read-only persisted status consumer |
| Defect-to-regression learning loop | Specified / adopted engineering direction | Not implemented as a formal product subsystem | Architecture document is not feature evidence |
| PostgreSQL platform persistence | Planned | Not applicable | Current storage is SQLite + JSON + files |
| React + TypeScript + Vite frontend | Planned | Not present | No independent frontend package/build/test setup |

## 3. Current frontend and backend mapping

The current frontend consists of:
- `backend/quality-engine/src/api_discovery/web/server.py`
- `backend/quality-engine/src/api_discovery/web/static/index.html`

There is no root-level `frontend/`, no `apps/web/`, and no independent React/Node frontend project.

| User workflow | Current state |
|---|---|
| Project list, registration/Git Clone, branch selection, metadata edit, project detail | Connected |
| Revision history and quality snapshots | Connected |
| API/DTO browsing, search, detail, Evidence | Connected |
| API/schema relationship navigation | Connected |
| Revision Diff and impact view | Connected |
| AI analysis, proposal inspection/review, convert approved proposal | Connected |
| Test asset list and selected lifecycle actions | Partial |
| Regression selection, RegressionPlan creation/view | Connected |
| Execution task list/detail | Partial |
| Execution start | Disabled; server route returns `503 execution_unavailable` |
| VerificationRun, TestCaseResult, TestReport, Artifact browsing | Incomplete |
| Quality gates, quality history, Finding lifecycle | No complete Web workflow |
| RepairTask, fix commit, regression verification | No complete Web workflow |
| Quality feedback and repair operations analytics | No complete Web workflow |

The Stage 3 frontend backlog is maintained in [Product Delivery Plan](PRODUCT_DELIVERY_PLAN.md).

## 4. Storage inventory

The current default platform data root is `.workspace/platform/` (subject to environment-variable overrides). The inventory below describes code-defined storage, not the actual contents of a developer's local workspace.

The Web server also configures a verification coordination root via `QE_VERIFICATION_ROOT`, defaulting to `.workspace/platform/verification/`. This is a runtime/locking root, distinct from the JSON business-record repository `verification-records/`.

| Data | Current implementation/default location | Migration direction |
|---|---|---|
| Project registry | SQLite: `projects.sqlite3` | PostgreSQL relational tables |
| Quality snapshots and diffs | JSON repositories under `quality-assets/` | Relational identity/index + JSONB payload |
| AI analyses and proposals | JSON repositories under `ai-analyses/` | Relational records + JSONB |
| TestScenario/TestCase | JSON repositories under `test-assets/` | Relational identity/lifecycle + JSONB |
| RegressionPlan | JSON under `regression-plans/` | PostgreSQL + JSONB |
| ExecutionTask and task snapshots | JSON under `execution-tasks/` | PostgreSQL task state + JSONB snapshot where useful |
| Execution task review/audit events | JSON-backed task records/events | Append-only relational event records |
| VerificationRun / ExecutionRecord / TestCaseResult / TestReport | JSON under `verification-records/` | PostgreSQL relational records |
| ArtifactRecord metadata | JSON under `verification-records/` | PostgreSQL metadata; file/object bytes remain external |
| QualityGateEvaluation | JSON under `verification-records/` | PostgreSQL policy-versioned decision records |
| Finding / RepairTask / FixCommit / audit events | JSON under `verification-records/` | PostgreSQL relational records and append-only events |
| Docker executor resource ownership ledger | JSON under `executor-resources/` | Evaluate PostgreSQL plus local daemon/recovery semantics; do not assume DB alone can clean up resources |

### Non-database storage boundaries

- JUnit XML, logs, screenshots, and other artifact bytes remain file/object storage. PostgreSQL stores metadata, checksums, size, provenance, and storage references.
- Customer source checkouts and `.workspace/ruoyi` remain external workspaces; do not migrate source trees into PostgreSQL.
- RuoYi Compose MySQL 8.4 and Redis 7.4 are dependencies of the system under test, not platform databases.
- Secrets and environment configuration remain in secure configuration/secret management, not JSON business records or database payloads.
- JSON business records are not the same as JSON configuration files. Do not migrate every JSON file indiscriminately.

See [Storage Migration Baseline](STORAGE_MIGRATION_BASELINE.md) for migration risks and target boundaries.

## 5. Evidence and limitations

- Current `main` exact-SHA GitHub Actions run #52682029411 completed successfully.
- The previous documented full-suite baseline at `9056832a50a9a2a5978495051281702a803a4bc2` reported 515 passed, 3 skipped, 0 failed; the dedicated real-Docker integration step reported 2 passed. Those counts belong to that earlier SHA only.
- The current run was checked for conclusion, but its complete job logs/test totals were not retrieved during this documentation review. Do not copy the previous SHA's totals onto the current SHA.
- A green CI workflow does not prove all runtime integrations or all product workflows.
- No local `.workspace` contents were inspected; only code-defined paths and repository implementations were inventoried.
- Subsequent validation at `d9bed08fbf947a92e2786c2b8ddb6ee6619f7c4d` passed the Docker cleanup focused independent verification and the exact-SHA CI run (real Docker integration plus complete pytest). This later evidence does not retroactively change the historical `aa2276d` baseline or its CI totals.

## 6. Active engineering sequence

The next engineering stages are strictly serial:
1. Documentation calibration (this stage).
2. PostgreSQL storage architecture migration.
3. Complete the missing Web workflows in the existing HTML/JavaScript frontend.
4. Establish a separate React + TypeScript + Vite frontend.

Each stage requires independent read-only acceptance against its exact final commit before the next stage begins.

# Implementation Baseline

> Implementation/code baseline: `f5afe51463f1348b1f18831a702d6739c7bd9678` on `main` (reviewed 2026-12-30; Stage 1B changes are Markdown-only).
>
> Exact-SHA GitHub Actions workflow: [Quality Engine Tests #52689928662](https://github.com/yanglangjun/quality-engineering-platform/actions/runs/52689928662) — completed successfully, including real Docker executor integration and the complete pytest suite.
>
> Original Stage 1 documentation calibration and follow-up documentation revisions are independently accepted (PASS) at this exact repository baseline.
>
> **Historical implementation snapshot:** this document records implementation and storage inventory at the stated 2026-12-30 baseline. It is not the current persistence specification. Its SQLite/JSON storage inventory and former migration targets are retained for historical code understanding only. [ADR-004](architecture/ADR-004-no-historical-data-migration.md) supersedes all historical-data migration expectations; [Persistence Architecture](architecture/PERSISTENCE_ARCHITECTURE.md) defines the current target.

## 1. Status semantics

Do not treat implementation, verification and productization as one linear state machine. Record capability state across independent dimensions:

| Dimension | Values | Meaning |
|---|---|---|
| Planning | Planned / Specified | Direction agreed; behavioral contract may exist |
| Implementation | Not Implemented / Partial / Implemented | Actual source/domain/service state |
| Exposure | Not Exposed / API or CLI Exposed / Web Partial / Web Connected | Real entry points and workflow completeness |
| CI evidence | Not Verified / CI Verified (SHA + scope) | Automated checks that actually ran for an exact SHA |
| Independent evidence | Not Accepted / Independently Accepted (SHA + scope) | Read-only independent verification for an exact SHA |
| Productization | Not Productized / Partial / Productized | Complete intended-user workflow with operational, security and acceptance evidence |

These dimensions are independent. A capability may be implemented but not exposed; CI-verified but not independently accepted; or previously productized while a newer change awaits verification. Always record SHA, test scope and evidence date. A green repository-wide CI run does not automatically prove every feature.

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
| PostgreSQL platform persistence | Implemented for Project Registry; broader persistence rebuild in progress | Backend PostgreSQL foundation | Historical baseline status only; no historical data import under ADR-004 |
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

## 4. API and automated-test traceability

This is a route-group and representative-test map, not a claim that every domain service is exposed through HTTP.

| Capability | Current API / entry point | Representative implementation and tests |
|---|---|---|
| Project registry and Git onboarding | GET/POST /api/projects; POST /api/projects/clone; project detail, connection, revisions and branch routes; GET /api/git/branches | projects/service.py; tests/unit/test_v1_project_workspace.py |
| Java API scanning | POST /api/projects/{id}/quality-assets/discover | adapters/java/controller_scanner.py; tests/unit/test_java_controller_scanner.py |
| DTO/schema scanning and relationships | Discovery workflow; GET quality-assets/apis, /schemas, /relationships | adapters/java/dto_scanner.py, discovery/d2_discovery.py; tests/unit/test_java_dto_scanner.py and test_d2_schema_relationship_discovery.py |
| Snapshot, diff and impact | GET quality-assets/summary, /snapshots; POST /quality-assets/diffs; GET /quality-assets/diffs/{diff_id} | versioning/, diff/; tests/unit/test_d3_quality_asset_versioning.py |
| AI risk analysis and proposals | POST /quality-assets/diffs/{diff_id}/analyses; GET /quality-assets/analyses[/{analysis_id}]; POST proposal review | ai_analysis/service.py; tests/test_v3_ai_analysis.py |
| Test assets | GET /quality-assets/test-assets; GET scenarios/cases/{id}; PATCH scenarios/cases/{id}/status; POST proposal conversion | test_assets/service.py and repository.py; tests/unit/test_p4_test_asset_management.py, test_v32_test_asset_lifecycle.py |
| Regression selection/plans | POST regression-selection; POST/GET regression-plans; GET regression-plans/{plan_id} | test_assets/regression.py and regression_plans.py; tests/unit/test_v33_regression_selection.py and test_v34_regression_plans.py |
| Execution task inspection | GET regression-plans/{plan_id}/execution-tasks and /{task_id}; POST /{task_id}/resolve | verification/execution_tasks.py and durable_execution.py; tests/unit/test_v342_durable_execution.py, test_web_operator_resolution.py |
| Execution launch | POST /regression-plans/{plan_id}/execution-tasks/{task_id}/start returns 503 execution_unavailable | Route intentionally unavailable in current Web service; no productized launch path |
| Run/result/report/artifact retrieval | No complete Web browsing API/workflow | verification/service.py and repository.py; tests/unit/test_p5_3_1_verification_persistence.py, test_p5_3_3_junit.py, test_p5_3_4_run_service.py |
| Quality gates, Finding and repair workflows | No corresponding complete Web API workflow | verification/quality_gate.py, findings.py, repair_tasks.py; tests/unit/test_p6_1_quality_gate.py through test_p6_10_ci_status.py |
| CI quality-gate status | qe-quality-gate-status CLI reads persisted evaluations; it does not execute tests or evaluate a gate | cli/quality_gate.py; tests/unit/test_p6_11_ci_status_cli.py |

Representative execution coverage also includes tests/unit/test_p5_execution_foundation.py, test_p5_2_docker_executor.py, integration/test_p5_2_docker_executor_integration.py, tests/unit/test_p5_3_2_dispatch.py, test_p5_3_2_http_workload.py and test_p5_3_4_http_runner.py. The current GitHub Actions workflow provisions Docker, runs the real Docker executor integration profile, then the complete pytest suite. Test filenames are traceability pointers, not proof that every behavior in a capability is covered.

## 5. Storage inventory

The current default platform data root is `.workspace/platform/` (subject to environment-variable overrides). The inventory below describes code-defined storage, not the actual contents of a developer's local workspace.

The Web server also configures a verification coordination root via `QE_VERIFICATION_ROOT`, defaulting to `.workspace/platform/verification/`. This is a runtime/locking root, distinct from the JSON business-record repository `verification-records/`.

| Data | Historical implementation/default location at this baseline | Former target (superseded; no historical data import) |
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
| Finding lifecycle (derived from FindingEvent records), RepairTask, FixCommit and workflow/audit events | JSON under `verification-records/` | PostgreSQL relational lifecycle records and append-only events |
| Docker executor resource ownership ledger | JSON under `executor-resources/` | Evaluate PostgreSQL plus local daemon/recovery semantics; do not assume DB alone can clean up resources |

### Non-database storage boundaries

- JUnit XML, logs, screenshots, and other artifact bytes remain file/object storage. PostgreSQL stores metadata, checksums, size, provenance, and storage references.
- Customer source checkouts and `.workspace/ruoyi` remain external workspaces; do not migrate source trees into PostgreSQL.
- RuoYi Compose MySQL 8.4 and Redis 7.4 are dependencies of the system under test, not platform databases.
- Secrets and environment configuration remain in secure configuration/secret management, not JSON business records or database payloads.
- JSON business records are not the same as JSON configuration files. Do not migrate every JSON file indiscriminately.

See [Persistence Architecture](architecture/PERSISTENCE_ARCHITECTURE.md) and [ADR-004](architecture/ADR-004-no-historical-data-migration.md) for current storage boundaries and the no-historical-data-import decision. The inventory above is not an instruction to migrate those records.

## 6. Evidence and limitations

- Original Stage 1 follow-up baseline `f5afe51463f1348b1f18831a702d6739c7bd9678`: CI Run 52689928662 completed successfully. The Python test-suite job included Docker image provisioning, real Docker executor integration and complete pytest; the exact-SHA independent documentation re-verification passed.
- Focused Docker executor behavior at `d9bed08fbf947a92e2786c2b8ddb6ee6619f7c4d` was independently accepted, with the non-blocking timing and explicit-field-assertion observations recorded in PROJECT_CONTEXT.md.
- Do not transfer historical test counts from earlier SHAs to the current baseline.
- A green CI workflow does not prove every runtime integration or every product workflow.
- No local `.workspace` contents were inspected; only code-defined paths and repository implementations were inventoried.

## 7. Active engineering sequence

This section records the former engineering sequence and is retained as historical evidence only. The Stage 1B/Stage 2 gate is superseded by the integrated implementation roadmap and ADR-004. The PostgreSQL foundation and Project Registry application cutover are established; the remaining persistence work rebuilds the required domain model from an empty database without importing historical business records.

See [Integrated Architecture Implementation Roadmap](architecture/IMPLEMENTATION_ROADMAP_AND_DOMAIN_DECISIONS.md), [Persistence Architecture](architecture/PERSISTENCE_ARCHITECTURE.md), and [ADR-004](architecture/ADR-004-no-historical-data-migration.md).

# Storage Migration Baseline

## Purpose and baseline

This is the code-backed current storage inventory and target design input for Stage 2. It is not a completed migration or SQL schema.

**Current baseline:** main at f5afe51463f1348b1f18831a702d6739c7bd9678, reviewed 2026-12-30. Paths below are code-defined defaults; local .workspace contents have not been inspected.

## 1. Current persistence architecture

The platform currently combines SQLite, independent JSON repositories, filesystem artifacts and external Git workspaces.

### SQLite project registry

Implementation: backend/quality-engine/src/api_discovery/projects/service.py.

- Standard-library sqlite3; no SQLAlchemy ORM or Alembic framework currently exists.
- Default: .workspace/platform/projects.sqlite3; override: QE_PROJECT_DATABASE.
- projects stores project_id, name, source_path, language, framework, notes, created_at, source_type, repository_url, default_branch and test_branch.
- Schema evolution uses application-level inspection and additive ALTER TABLE.
- Git revisions are read from the repository. ProjectRevision is a value object; no independent durable revision repository currently exists.

### JSON repositories

The Web server derives defaults from the project database parent; environment variables can override roots.

| Domain | Implementation | Default root | Persisted shape |
|---|---|---|---|
| Quality assets | JsonQualityAssetRepository / QualityAssetService | quality-assets/ | Per-project snapshot directories; manifest plus API, schema, effective-schema, relationship, diagnostic and fingerprint JSON payloads; diff JSON |
| AI analysis | JsonAnalysisRepository | ai-analyses/ | Project-scoped analysis JSON; risk/proposal output and review state |
| Test assets | JsonTestAssetRepository | test-assets/ | Individual TestScenario and TestCase JSON; steps/assertions nested |
| Regression plans | JsonRegressionPlanRepository | regression-plans/ | Project-scoped plan JSON; selected case IDs, fingerprints, impact and lifecycle |
| Execution tasks | JsonExecutionTaskRepository | execution-tasks/ | Authoritative task state, immutable snapshots, idempotency and operator-resolution intent/event data; derived indexes |
| Verification records | JsonVerificationRepository | verification-records/ | Separate records for runs, executions, case results, reports, artifact metadata, quality gates, findings/events, repair tasks/events, fix commits and repair verifications |
| Executor ownership | ExecutionResourceRegistry | executor-resources/ | Append-only per-run/per-execution resource lifecycle events for process/container recovery |

The task repository and verification-record repository are separate consistency domains. QE_VERIFICATION_ROOT defaults to .workspace/platform/verification/ and holds runtime coordination/owner-lock state; it is distinct from verification-records/.

The executor ownership ledger is separate from task and VerificationRun records. PostgreSQL cannot prove a local process or Docker resource is absent; recovery must reconcile persisted ownership evidence against the actual executor/daemon.

### Filesystem and external data

- ArtifactRecord metadata is in verification-records; JUnit XML, logs, screenshots and other artifact bytes remain in filesystem storage under a configured artifact root.
- Customer repositories/worktrees are external workspace data. .workspace/ruoyi is an external system-under-test fixture and must not be migrated or modified.
- RuoYi Compose MySQL 8.4 and Redis 7.4 belong to the target application, not platform storage.
- Environment variables, API tokens, Git credentials and provider secrets belong in secure configuration/secret management, not ordinary JSON, JSONB or logs.
- Test fixtures and disposable runtime outputs are not production business records.

## 2. Current domain implementation facts

| Domain | Current implementation |
|---|---|
| Project | Persisted in SQLite |
| Repository/branch | URL and branch metadata on Project; Git remains external |
| ProjectRevision | Value object/Git reference, not independent repository |
| QualitySnapshot | JSON, project/revision scoped |
| QualityAsset | API/schema/effective-schema/relationship payloads embedded in snapshot JSON |
| Diff/Impact | JSON diff payload |
| AI Analysis/Proposal | Project-scoped JSON record; proposals and review state embedded |
| TestScenario/TestCase | Individual JSON records; nested steps/assertions |
| RegressionPlan | JSON; selected IDs and fingerprints embedded |
| ExecutionTask | JSON authoritative state, immutable snapshot and recovery/event data |
| VerificationRun/ExecutionRecord/TestCaseResult/TestReport | Distinct JSON records |
| ArtifactRecord | JSON metadata; bytes external |
| QualityGateEvaluation | JSON policy snapshot/decision with run provenance |
| Finding/FindingEvent | JSON records and append-only lifecycle events |
| RepairTask/RepairTaskEvent | JSON records and workflow events |
| FixCommit/RepairVerification | JSON records |
| Executor resource events | Append-only JSON ownership ledger |
| AgentRun/Knowledge/Strategy | Not implemented as durable product domains |

## 3. PostgreSQL target boundaries

### Relational modeling rule

Use relational columns and constraints for identity, ownership/scope, lifecycle, state transitions, concurrency/version, relationships, uniqueness, query filters and audit ordering. Use JSONB for bounded, versioned nested payloads whose internal shape is expected to evolve. Do not replace domain modeling with one generic JSONB table.

| Domain | Relational candidates | JSONB candidates |
|---|---|---|
| Project | projects; repository metadata can remain on Project initially | Non-queryable project settings only |
| Revision/snapshot | project_revisions if a durable revision catalog is justified; quality_snapshots | Scanner diagnostics and versioned payload fragments |
| Quality assets | quality_assets identity/type/project/snapshot/fingerprint; typed quality_asset_relationships | Flexible schema/annotation details |
| Diff/impact | quality_diffs; diff entries/impact paths if independently queried | Bounded explanations/diagnostics |
| AI analysis | ai_analyses; proposal rows when independently reviewed/referenced | Structured model output and bounded context metadata |
| Test assets | test_scenarios, test_cases with project/scenario/lifecycle/version | Ordered steps, assertions, test data |
| Regression | regression_plans; regression_plan_cases association rows | Selection explanation, fingerprints and bounded planning metadata |
| Execution tasks | execution_tasks, immutable snapshots, append-only task events and idempotency constraints | Frozen request/configuration snapshot |
| Verification | verification_runs, execution_records, test_case_results, test_reports | Bounded diagnostics/parser metadata |
| Artifacts | artifact_records with hash, size, media type, run linkage and storage key | Optional non-authoritative metadata |
| Governance | quality_gate_evaluations, findings/events, repair_tasks/events, fix_commits, repair_verifications | Bounded policy/config snapshots |
| Executor ownership | executor_resource_events with run/execution identity, sequence and event type | Bounded adapter-specific resource identity, never secrets |

Do not create a standalone Repository aggregate merely to mirror a future multi-repository concept. The current Project has one Git repository; normalize only if multiple repositories per project become a confirmed requirement.

Normalize quality-asset and relationship identities where independent lookup, graph traversal, uniqueness or cross-snapshot comparison requires it. Preserve immutable snapshot provenance and deterministic fingerprints.

## 4. Transaction, audit and recovery invariants

Stage 2 must preserve or strengthen these invariants:

1. Commit task state, attempt allocation, immutable snapshot reference and idempotency binding atomically.
2. Append state-transition/audit events in the same database transaction as the authoritative state change.
3. Preserve optimistic concurrency with row versions or compare-and-swap updates.
4. Keep ExecutionTask and VerificationRun as separate state machines; neither state implies the other's result.
5. Treat executor processes/containers as external systems. Persist ownership intent/observations, then perform bounded reconciliation against the actual executor.
6. Never infer process/container absence from a missing DB row or completed task.
7. Reconcile report/result counts against the exact run and selected cases.
8. Coordinate artifact metadata with byte transfer through temporary writes, checksums, metadata commit and orphan reconciliation.
9. Enforce idempotency and uniqueness for retries, attempts and event sequence.
10. Preserve single-host execution ownership unless distributed runners are separately designed and accepted.

Execution and case outcomes are immutable evidence once accepted. Corrections should be represented through a new parse/reconciliation version or superseding record, not silent mutation. Finding/repair lifecycle events remain append-only; current state may be a transactional projection.

## 5. Migration tooling and rollout

Current code has no ORM or schema migration framework. Stage 2 must decide and record one before implementation. Recommended candidate: SQLAlchemy 2.x + Alembic; direct psycopg is a lighter alternative if the project intentionally avoids an ORM. This is a pending Stage 2 ADR, not a current dependency.

Migration should be deterministic, restartable and auditable: source backup; dry-run; stable ID preservation; bounded batches; idempotent reruns; reconciliation of counts, identities, hashes, relationships and event sequences; read-only source export during verification; explicit cutover/rollback or forward-fix policy; tested joint restore of PostgreSQL and artifact storage. Do not maintain two writable sources of truth indefinitely.

## 6. Future growth domains — conceptual only

These are not Stage 2 table requirements.

- **Agent runtime:** AgentDefinition/Version, AgentRun, ExecutionPlan, ExecutionStep, ToolInvocation, AgentEvaluation. Runs should retain tenant/project scope, agent/strategy versions, provider/model, context digest, step/tool sequence, approvals, checkpoints, costs, timestamps and independently verified outcomes.
- **Quality Experience / Knowledge:** QualityExperience, KnowledgeItem, KnowledgeVersion, KnowledgeEvidence, KnowledgeUsage, KnowledgeEvaluation. Preserve source task/run/step/evidence; distinguish raw observation, candidate and validated knowledge; version scope, applicability, confidence, validation, approval, publication/deprecation and outcomes.
- **Quality Intelligence / Strategy:** Strategy, StrategyVersion, StrategyExperiment, Evaluation, EvaluationMetric, EvaluationResult, StrategyPromotion/Rollback. Experiments identify baseline/candidate versions, population, metrics, observation window, guardrails and evaluation method. Promotion is authorized and reversible.
- **Governance:** Tenant, workspace/project scope, Approval, Policy, AuditEvent and AccessControl are future concepts; current app has no SaaS tenant or complete RBAC subsystem.

Before Stage 2 schema freeze, decide the minimum ownership boundary. Recommended: define a tenant/workspace scope at aggregate roots and enforce scope-consistent foreign keys, while deferring tenant administration, billing and full enterprise RBAC. Do not add arbitrary tenant columns to every table without a coherent ownership model. Project-private knowledge remains project/tenant scoped; cross-project sharing requires explicit authorization and validation. Private deployments may use a single-tenant scope.

## 7. Search and vector retrieval

PostgreSQL + JSONB is sufficient for Stage 2. Start knowledge retrieval with metadata filters and PostgreSQL full-text search where useful. pgvector is a reasonable optional extension only after a validated semantic retrieval use case exists; embeddings are derived, rebuildable indexes over approved KnowledgeVersion content. Do not introduce a separate vector database before measuring scale, latency, isolation and operations.

## 8. Stage 2 non-goals

Do not create the full Agent Runtime, Knowledge extraction/review or Strategy Optimization workflows; do not create every conceptual future table; do not implement SaaS administration/full RBAC or distributed runners; do not move customer source, logs, screenshots, JUnit XML or artifact bytes into PostgreSQL by default; do not migrate RuoYi MySQL/Redis; do not introduce React or close frontend gaps in Stage 2.

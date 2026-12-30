# Storage Migration Baseline

## Purpose and baseline

This document records the platform's current storage implementations and the boundaries for the PostgreSQL migration. It is a factual baseline, not a completed migration design.

Baseline: `main` at `aa2276d08c78bf7ad15c2602b0811d678fa3ad4d`, reviewed 2026-12-30.

## 1. Current storage architecture

The platform currently combines:
1. SQLite for the project registry.
2. JSON-file repositories for multiple domain records.
3. Filesystem storage for execution artifacts and workspace data.

The Web server's default platform data root is `.workspace/platform/`. Exact roots may be overridden by environment variables; the inventory describes defaults defined by the code, not local runtime contents.

The Web server also uses `QE_VERIFICATION_ROOT` for verification coordination/locking data. Its default is `.workspace/platform/verification/`; this runtime root is separate from the JSON business-record repository `verification-records/`.

### SQLite

**Project registry**
- Implementation: `backend/quality-engine/src/api_discovery/projects/service.py`.
- Driver: Python standard-library `sqlite3`; no SQLAlchemy ORM or Alembic migration framework was identified in the reviewed implementation.
- Default database: `.workspace/platform/projects.sqlite3`.
- Core project fields include project identity/name, source path, language/framework, notes, creation time, source type, repository URL, default branch, and test branch.
- Schema evolution currently uses application-level inspection and additive `ALTER TABLE` logic rather than a dedicated migration framework.

### JSON repositories

| Repository/domain | Default root | Record families |
|---|---|---|
| Quality assets | `quality-assets/` | Revision-bound snapshots and diffs |
| AI analysis | `ai-analyses/` | AI analyses, risk results, proposals and review state |
| Test assets | `test-assets/` | TestScenario and TestCase |
| Regression plans | `regression-plans/` | RegressionPlan |
| Execution tasks | `execution-tasks/` | ExecutionTask, task snapshots and task review/event data |
| Verification | `verification-records/` | VerificationRun, ExecutionRecord, TestCaseResult, TestReport, ArtifactRecord metadata, QualityGateEvaluation, Finding, RepairTask, FixCommit and audit/workflow events |
| Executor resources | `executor-resources/` | Docker resource ownership/reconciliation ledger |

### Filesystem and external data

- JUnit XML, execution logs, screenshots, attachments, and other artifact bytes are filesystem artifacts today. Keep bytes in file/object storage; persist metadata, hash, size, media type, provenance, and storage key in PostgreSQL.
- Project source checkouts and the RuoYi fixture remain workspace data, not database blobs.
- RuoYi Compose MySQL 8.4 and Redis 7.4 belong to the target application fixture and are not the platform's storage.
- Secrets, tokens, and runtime environment variables must remain in secret/configuration systems.

## 2. Recommended PostgreSQL target boundaries

| Data family | Target representation |
|---|---|
| Project registry and repository/branch metadata | Normalized relational tables with uniqueness and foreign keys |
| Revisions and snapshot identity | Relational identity/index tables |
| Snapshot/diff payloads | Relational headers and JSONB for versioned structured payloads where appropriate |
| AI analysis/proposals | Relational lifecycle/provenance columns + JSONB structured model payload |
| TestScenario/TestCase | Relational identity, project scope, lifecycle, concurrency version + JSONB steps/assertions |
| RegressionPlan | Relational identity, lifecycle and references + JSONB selection/configuration |
| ExecutionTask | Relational state machine, lease/attempt/version and audit events; JSONB only for bounded snapshots |
| VerificationRun/ExecutionRecord/TestCaseResult/TestReport | Relational records with explicit foreign keys, uniqueness and queryable status/time fields |
| ArtifactRecord | Relational metadata and external storage key; bytes remain outside the database |
| QualityGateEvaluation | Immutable relational decision with policy version/snapshot and provenance |
| Finding/RepairTask/FixCommit | Relational lifecycle records and append-only audit/workflow events |
| Executor resource ownership | Durable ownership/reconciliation records plus explicit integration with the local Docker daemon |

Do not put every domain object into one generic JSONB table. Use relational columns for identity, ownership, lifecycle, concurrency, relationships, uniqueness, and query patterns; reserve JSONB for versioned, naturally nested payloads whose schema is explicitly versioned.

## 3. Migration risks and design requirements

1. **Cross-store consistency:** current SQLite and independent JSON repositories do not share a global transaction. Identify invariants and transaction boundaries before moving them.
2. **Atomicity and crash recovery:** define how writes, event append, snapshots, and related records behave across process crash and partial migration.
3. **Concurrency:** preserve optimistic version checks and test concurrent writers across processes. Database transactions should replace ad hoc file locking where appropriate.
4. **Event integrity:** audit, review, repair, and executor ownership events must be append-only where required; define ordering and idempotency.
5. **Resource reconciliation:** a PostgreSQL record cannot itself remove a Docker container/network. Define recovery when DB state and daemon state disagree, including daemon unavailable/restarted cases.
6. **Artifact consistency:** define upload/write ordering, checksum verification, missing/corrupt artifact handling, retention, and orphan cleanup.
7. **Path and tenant/project isolation:** preserve workspace containment and prevent cross-project references or unsafe storage keys.
8. **Schema evolution:** adopt explicit migration tooling, ordered migrations, rollback/forward-fix policy, and compatibility tests.
9. **Backup and restore:** include PostgreSQL and artifact storage in a consistent backup/restore plan; test restore, not just backup creation.
10. **Operational configuration:** connection pooling, credentials, TLS, health checks, startup behavior, and local developer setup need explicit handling.

## 4. Migration principles

- Preserve stable IDs and externally visible API contracts unless a separately reviewed breaking change is required.
- Migrate data with deterministic, idempotent, restartable steps and a verifiable source-to-target reconciliation report.
- Keep a read-only compatibility/export path during transition; do not maintain two writable sources of truth indefinitely.
- Preserve historical audit/provenance and do not silently discard unknown fields.
- Use PostgreSQL JSONB selectively; relational integrity remains authoritative for lifecycle and ownership.
- Keep customer source and artifact bytes out of the relational database unless a separately justified requirement exists.
- Do not claim multi-host or multi-executor support merely because PostgreSQL has been introduced. Execution locality and Docker resource ownership remain explicit architecture constraints.

## 5. Out of scope for the migration

- Migrating the RuoYi system-under-test MySQL or Redis.
- Storing full source repositories in PostgreSQL.
- Replacing filesystem/object artifact storage with database BLOBs by default.
- Building a distributed worker fleet or multi-host executor as an implicit side effect.
- Introducing React/frontend work in the same stage.

The PostgreSQL stage must be independently accepted before frontend gap closure begins.

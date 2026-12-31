# QEP PostgreSQL Migration Plan

> Status: Adopted migration direction; tooling ADR is part of WP-00
> Target: independently deployed PostgreSQL for QEP platform business data
> Source inventory: [Quality Domain and Data Architecture](QUALITY_DOMAIN_AND_DATA_ARCHITECTURE.md)

## 1. Objective

Replace the current mixed persistence model—SQLite Project Registry plus project-scoped JSON/JSONL business repositories—with PostgreSQL as the authoritative platform business database.

This is not a request to put every file into PostgreSQL. Large artifacts, source repositories, credentials, secrets and external runtime state remain outside the relational database.

## 2. Verified current baseline

Code-backed defaults and existing architecture inventory show:

| Data | Current storage | Target |
|---|---|---|
| Project Registry | SQLite via stdlib sqlite3; `.workspace/platform/projects.sqlite3` | PostgreSQL relational tables |
| Quality snapshots/assets/diffs | Project-scoped JSON repositories | Relational identity/index + bounded JSONB payloads |
| AI analyses/proposals | JSON records | Relational records + bounded JSONB |
| TestScenario/TestCase | JSON records | Relational identity/lifecycle + JSONB for ordered nested steps/assertions where appropriate |
| RegressionPlan | JSON records | Relational records and associations |
| ExecutionTask/snapshots/idempotency | JSON-backed authoritative state | Transactional relational task/snapshot/idempotency records |
| Task/audit events | JSON/JSONL-backed records | Append-only relational event records |
| VerificationRun/ExecutionRecord/TestCaseResult/TestReport | JSON records | Relational records with explicit lifecycle and relationships |
| ArtifactRecord | JSON metadata | Relational metadata, hash, size, media type, ownership and storage key |
| Artifact bytes (JUnit XML, logs, screenshots, etc.) | Filesystem | Remain filesystem/object storage |
| Executor resource ownership events | JSONL/append-only file ledger | Relational event ledger only after its lifecycle/reconciliation role is confirmed |
| Source checkouts and external RuoYi | External workspaces | Remain external; never import into PostgreSQL |
| Secrets and Git credentials | Environment/credential helpers | Remain in secure configuration/secret management |

The RuoYi application's MySQL and Redis are not QEP's platform database and are explicitly out of scope.

## 3. Deployment boundary

PostgreSQL is an independently operated service with its own database, role, volume/storage, health check, backup and restore lifecycle. It may initially run on the same physical host as QEP for operational simplicity, but it is not embedded in the backend process and must not share the QEP application container filesystem.

- Backend receives a database URL or equivalent discrete connection settings through environment/configuration.
- Browser code never receives database credentials or direct database connectivity.
- Worker and qe-monitor do not access QEP's PostgreSQL directly.
- CI and local development use isolated disposable databases, never the stable database.
- The stable deployment uses a separately managed database instance and storage volume.
- Database migrations are explicit release artifacts; application startup must not silently perform destructive schema changes.

## 4. Independent development service

The repository provides a separate development-only Compose definition at `infrastructure/compose/docker-compose.qep-postgres.yml`. It creates a dedicated PostgreSQL 16 service and named volume, separate from the RuoYi MySQL/Redis Compose stack. The default host port is 5433 so it does not collide with the RuoYi MySQL port or an ordinary local PostgreSQL service. Configuration is supplied through the root `.env` file; copy `.env.example` and change the local password before starting it.

Start the isolated service with the single-line command:

```bash
bash scripts/dev/qep-postgres.sh up -d --wait qep-postgres
```

Run Alembic with the configured URL exported into the current shell:

```bash
set -a && source .env && set +a && cd backend/quality-engine && alembic upgrade head
```

This Compose service is a development/acceptance resource only. It does not point to, start, stop, migrate or replace the stable QEP database. Do not use `docker compose down -v` against a database containing data that must be retained.

## 5. Persistence toolchain decision

WP-00 must record the final toolchain ADR before implementation. Preferred option for the current Python backend:

- SQLAlchemy 2.x synchronous Core/ORM for explicit transactions and repository boundaries.
- Alembic for versioned schema migrations.
- psycopg 3 as the PostgreSQL driver.
- pytest fixtures using an isolated PostgreSQL service/container for integration tests.

The direct psycopg 3 alternative remains valid if the code-backed assessment shows the ORM/migration abstraction adds unjustified complexity. Do not combine two competing persistence frameworks.

## 6. Modeling rules

Relational columns and constraints own:
- stable IDs and aggregate identity;
- project/workspace scope;
- lifecycle/status and version;
- foreign-key relationships and uniqueness;
- idempotency keys and attempt allocation;
- event ordering and append-only audit history;
- queryable filters, timestamps and ownership.

JSONB is limited to:
- immutable request/configuration snapshots;
- bounded nested scenario steps/assertions;
- versioned scanner diagnostics and structured AI outputs;
- bounded adapter-specific metadata that is not independently queried.

Do not use one generic `documents` table as the replacement for all current repositories. Do not store arbitrary unbounded logs or artifact bytes in JSONB.

## 7. Transaction and recovery invariants

1. ExecutionTask state transition, attempt allocation, immutable snapshot reference and idempotency binding commit atomically.
2. Authoritative state changes and their append-only audit/workflow events commit in the same transaction.
3. Use row versions or compare-and-swap for optimistic concurrency.
4. ExecutionTask and VerificationRun remain separate state machines.
5. Retries are domain-aware and idempotent; do not blindly retry side-effecting business/API tests.
6. Artifact metadata and bytes use a bounded protocol: temporary file write, checksum, metadata commit, finalization and orphan reconciliation.
7. PostgreSQL state does not prove an external process/container is absent. Resource ownership must reconcile against the real executor/daemon.
8. Preserve exact project, full Commit SHA, task, attempt, case and artifact provenance.
9. Append-only event histories are not silently rewritten. Corrections create explicit superseding/reconciliation records.
10. Single-host ownership/serialization remains until distributed execution is separately accepted.

## 8. Migration procedure

### 7.1 Inventory and source freeze

- Enumerate every SQLite table and schema version.
- Enumerate each JSON/JSONL repository, schema version, record ID, project scope and write path.
- Inventory artifact roots and the relationship between artifact metadata and bytes.
- Identify legacy records, malformed files, duplicate IDs, orphaned artifacts and partial writes.
- Capture source counts, IDs, hashes and event sequence summaries.
- Create a verified backup of SQLite plus all relevant JSON/JSONL and artifact roots.

### 7.2 Deterministic export/import

- Export from read-only source snapshots.
- Preserve stable IDs and timestamps.
- Use deterministic ordering and bounded batches.
- Record a migration manifest with source file/table, record count, ID range/hash, destination mapping and completion checkpoint.
- Make each batch idempotent; interrupted runs can resume without duplicate records.
- Convert SQLite-specific types/constraints explicitly.
- Preserve JSON payload schema versions and event order.
- Do not infer missing business facts or silently discard malformed records; report them for explicit handling.

### 7.3 Reconciliation

Verify at minimum:
- table/source record counts and distinct IDs;
- project ownership and foreign-key consistency;
- task/run/attempt relationships and lifecycle state;
- idempotency keys and uniqueness constraints;
- append-only event sequence/order and actor attribution;
- report/case/artifact relationships;
- artifact file existence, size and SHA-256;
- query results for representative existing workflows.

A migration is not accepted merely because import completed without exceptions.

### 7.4 Cutover and recovery

- Test the complete procedure in an isolated environment first.
- At cutover, stop writes to the source stores, take a final source snapshot, import/reconcile the delta, and switch the application configuration to PostgreSQL as one controlled operation.
- Retain the source snapshot read-only until the new deployment is accepted and the retention period expires.
- Do not keep indefinite dual-write.
- Before PostgreSQL accepts new writes, rollback may restore the prior application and source snapshot.
- After PostgreSQL accepts new writes, rollback must preserve/replay those writes or use a forward-fix; simply switching back to an old SQLite/JSON snapshot would lose data.
- Stable cutover is a separate manually approved operation and is not part of ordinary development acceptance.

## 9. Backup and restore

- Define backup cadence, retention, encryption and off-host copy policy for the deployment.
- Test PostgreSQL logical/physical recovery as appropriate to the selected deployment.
- Back up artifact storage and PostgreSQL consistently; artifact metadata without artifact bytes is incomplete evidence.
- Perform restore drills in an isolated environment and verify referential and hash integrity.
- Never run backup/restore tests against the stable database.

## 10. Acceptance gates

- Fresh schema can be created from migrations.
- Existing schema upgrades are deterministic and versioned.
- All current storage domains have an explicit target and migration adapter.
- Interrupted migration resumes safely.
- Source/target records reconcile with no unexplained loss or duplication.
- Task/run state machines, idempotency, audit ordering and recovery behavior remain valid.
- Artifact bytes remain accessible and hash-identical.
- Backup/restore passes.
- Existing backend tests pass against PostgreSQL; no hidden SQLite fallback remains in the production configuration.
- Stable database remains untouched until separate manual promotion.

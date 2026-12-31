# Historical Acceptance Contract — WP-10/WP-11 PostgreSQL Project Registry Cutover

> **Historical record only — superseded for current and future work.** This contract is bound exclusively to target SHA `bbbe2820f6f40fce93c6166a293a2771863f1098`. It does not govern the persistence rebuild or any later commit. Its importer review criteria and former follow-up import/reconciliation plan must not be treated as authorization to import historical data. [ADR-004](docs/architecture/ADR-004-no-historical-data-migration.md) and [Persistence Architecture](docs/architecture/PERSISTENCE_ARCHITECTURE.md) are authoritative for the adopted no-historical-data-migration decision.

> Contract owner: ChatGPT (repository maintainer)
> Acceptance executor: Claude Code (DeepSeek API)
> Decision owner: repository owner
> Contract branch: `main`
> Round: WP-10/WP-11 — PostgreSQL Project Registry application cutover
> Target SHA: `bbbe2820f6f40fce93c6166a293a2771863f1098`
> Baseline SHA: `2fc3801d2ac2e10d0dad9eeac192a56cf9fa2eb0`
> Exact-SHA GitHub Actions run: [Quality Engine Tests #52986674226](https://github.com/yanglangjun/quality-engineering-platform/actions/runs/52986674226)
> Contract date: 2026-12-31

This contract covers the first application-level PostgreSQL cutover: Project Registry reads/writes now use PostgreSQL, while a separate read-only importer is provided for the legacy SQLite source. It does **not** claim that real workspace data has been imported or that JSON/JSONL repositories have been migrated.

## 1. Exact target and change boundary

Verify exactly:

`bbbe2820f6f40fce93c6166a293a2771863f1098`

Compare:

`2fc3801d2ac2e10d0dad9eeac192a56cf9fa2eb0..bbbe2820f6f40fce93c6166a293a2771863f1098`

Expected changed paths:

- `.env.example`
- `.github/workflows/quality-engine-tests.yml`
- `README.md`
- `backend/quality-engine/README.md`
- `backend/quality-engine/src/api_discovery/persistence/metadata.py`
- `backend/quality-engine/src/api_discovery/persistence/project_registry_import.py`
- `backend/quality-engine/src/api_discovery/projects/service.py`
- `backend/quality-engine/src/api_discovery/web/server.py`
- `backend/quality-engine/tests/conftest.py`
- `backend/quality-engine/tests/unit/test_independent_verification_api.py`
- `backend/quality-engine/tests/unit/test_p5_verification_results_api.py`
- `backend/quality-engine/tests/unit/test_postgresql_project_registry.py`
- `backend/quality-engine/tests/unit/test_v2_quality_asset_workspace.py`
- `docs/architecture/IMPLEMENTATION_TASK_BREAKDOWN.md`
- `docs/architecture/POSTGRESQL_MIGRATION_PLAN.md`
- `frontend/vite.config.ts`

No other paths are expected in this target diff.

## 2. Standard independent verification

Run the existing read-only verifier against the exact SHA:

```text
/verify-commit bbbe2820f6f40fce93c6166a293a2771863f1098
```

Use the existing verifier's standard procedure; do not repeat generic preflight/test instructions.

Read-only constraints:
- Do not edit, format, stage, commit, push, switch branches or move Git refs.
- Do not change any local user data, workspace SQLite/JSON/JSONL files, artifact files or ignored reports.
- Do not execute the importer against the user's real workspace SQLite file.
- Do not start, stop, migrate, recreate or inspect the stable QEP deployment or its database.
- Do not start/stop the RuoYi stack, modify `.workspace/ruoyi`, or operate Docker/WSL outside the verifier's approved isolated tests.
- Do not run the QEP development PostgreSQL Compose service against any pre-existing database volume.

## 3. PostgreSQL Project Registry runtime

Verify:

- `ProjectRegistry` uses the injected SQLAlchemy engine and PostgreSQL Core table for insert, list, get, update, delete and built-in project registration.
- There is no SQLite runtime fallback or automatic SQLite schema creation in `projects/service.py`.
- Project Registry creation preserves existing validation, Git branch behavior, uniqueness handling, project IDs and API response shape.
- PostgreSQL ordering is portable and does not depend on SQLite-only `NOCASE` collation.
- The backend composition root requires `QE_DATABASE_URL`, checks PostgreSQL readiness and refuses to start if the `projects` schema is absent.
- Application startup does not run Alembic or mutate schema automatically.
- Startup errors do not print database credentials/connection URL details.
- The filesystem data root remains separate from database connectivity; existing collaboration inbox and artifact roots are not redirected into PostgreSQL.

## 4. Legacy SQLite importer

Review `api_discovery.persistence.project_registry_import`:

- SQLite is opened in URI read-only mode; no SQLite writes, schema upgrades, deletes or checkpoints occur.
- Source columns are inspected and legacy optional columns are handled safely.
- Project IDs, source paths, names, notes, repository metadata and timestamps are preserved.
- Known historical language/framework aliases are normalized.
- Missing test branch is backfilled only by reading the current Git branch; failures leave it unset rather than fabricating a value.
- Import is idempotent by project ID.
- Existing matching records are skipped; a same-ID record with different content or a source-path ownership conflict is rejected, never overwritten.
- All imported rows are committed transactionally.
- Import counts distinguish imported and already-imported records.
- CLI requires the configured PostgreSQL URL and defaults to the legacy path only as a source argument.

Do not run the importer against any actual workspace file during this review. Its integration tests use disposable SQLite fixtures and the isolated CI PostgreSQL service.

## 5. PostgreSQL-backed tests and CI

The exact target is associated with GitHub Actions run `52986674226`, completed successfully:

- Python test suite: **571 passed, 3 skipped**.
- PostgreSQL schema migrations: **success** — empty database upgrade, migration head verification, downgrade and re-upgrade.
- React frontend typecheck/build: **success**.
- Overall workflow: **success**.

Verify that:
- The Python test job provisions its own PostgreSQL 16 service and applies Alembic before pytest.
- The Project Registry integration tests run against PostgreSQL, not a SQLite fallback.
- Test fixtures isolate Project Registry rows between tests.
- Tests that previously manipulated `registry.database` directly now use PostgreSQL operations.
- The legacy metadata-normalization test now exercises the explicit importer.

## 6. Frontend and CI hygiene

- Confirm Vite loads only the `QEP_` environment prefix for the API proxy target.
- Confirm no database URL or password is exposed to the browser bundle.
- Confirm GitHub Actions uses the updated Node 24-compatible action major versions.
- Frontend remains a scaffold; no System Testing or Acceptance Testing browser journey is claimed as implemented.

## 7. Explicit non-goals and data safety

This increment does **not**:
- import any real SQLite Project Registry data;
- migrate JSON/JSONL repositories;
- remove or rewrite the legacy SQLite file;
- migrate Artifact bytes or change their filesystem roots;
- migrate stable deployment data or change stable configuration;
- migrate RuoYi MySQL/Redis;
- retire the legacy HTML frontend;
- implement the remaining quality-domain tables.

At the time of this historical WP-10/WP-11 round, the old SQLite database was described as a potential migration source and the PostgreSQL Project Registry could be empty. That description is superseded by ADR-004: the legacy SQLite database is reference material only and is not an approved import source. The redesigned system starts from an empty business database; do not import historical records.

## 8. Final result

Return exactly one of PASS, PASS_WITH_WARNINGS, FAIL or BLOCKED, with:
- exact target SHA;
- exact-SHA CI conclusions;
- test/verifier evidence;
- any persistence, migration, data-loss, concurrency or security findings;
- explicit confirmation that no real SQLite source, JSON/JSONL data, artifact data or stable environment was modified.

This was the next-step proposal for the historical WP-10/WP-11 round only and is superseded. No backup-and-import, Project Registry reconciliation, JSON/JSONL migration or historical data adoption is authorized by this document. Do not execute the former proposal. Any future exception requires a separate explicit decision by the repository owner.

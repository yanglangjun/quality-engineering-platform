# Acceptance Contract

> Contract owner: ChatGPT (repository maintainer)
> Acceptance executor: Claude Code (DeepSeek API)
> Decision owner: repository owner
> Contract branch: `main`
> Round: Integrated architecture modernization — PostgreSQL and frontend foundations
> Target commit: `cde0579bdf6a2a1a351657c44f5ac272a0f19e9c`
> Comparison baseline: `461a2863474d47c9ba4788a8e1ad90f6279210b3`
> GitHub Actions run: [Quality Engine Tests #52979745855](https://github.com/yanglangjun/quality-engineering-platform/actions/runs/52979745855)
> Contract date: 2026-12-31

This contract supersedes the previous acceptance round for this modernization target only. The target is the implementation commit above; this contract update is a separate documentation commit. Do not silently change the target SHA.

## 1. Round objective

Independently verify the first integrated modernization increment:

1. Formal product/architecture roadmap, frontend architecture, PostgreSQL migration plan, tooling ADR, baseline audit and work-package breakdown.
2. PostgreSQL persistence foundation using SQLAlchemy 2.x Core, Alembic and psycopg 3.
3. PostgreSQL URL validation/readiness helper and initial Project Registry schema migration.
4. Separate development-only PostgreSQL Compose service and example configuration, isolated from the RuoYi MySQL/Redis stack.
5. Independent React 19 + TypeScript 5.8 + Vite 6 + React Router 7 frontend scaffold under `frontend/`.
6. Independent CI jobs for PostgreSQL schema migration and frontend typecheck/build.
7. Preservation of stable deployment, existing SQLite/JSON source data and legacy HTML UI.

This is a foundation increment only. It does not claim that existing SQLite/JSON data has already been migrated or that the running QEP application has switched to PostgreSQL.

## 2. Exact change boundary

Compare:

`461a2863474d47c9ba4788a8e1ad90f6279210b3..cde0579bdf6a2a1a351657c44f5ac272a0f19e9c`

Expected changed paths:

- `.env.example`
- `.github/workflows/quality-engine-tests.yml`
- `README.md`
- `backend/quality-engine/README.md`
- `backend/quality-engine/alembic.ini`
- `backend/quality-engine/migrations/env.py`
- `backend/quality-engine/migrations/script.py.mako`
- `backend/quality-engine/migrations/versions/0001_create_projects.py`
- `backend/quality-engine/pyproject.toml`
- `backend/quality-engine/src/api_discovery/persistence/__init__.py`
- `backend/quality-engine/src/api_discovery/persistence/database.py`
- `backend/quality-engine/src/api_discovery/persistence/metadata.py`
- `backend/quality-engine/tests/unit/test_postgresql_persistence_foundation.py`
- `docs/ENGINEERING_UPGRADE_ROADMAP.md`
- `docs/STORAGE_MIGRATION_BASELINE.md`
- `docs/architecture/ADR-003-postgresql-persistence-tooling.md`
- `docs/architecture/BASELINE_AUDIT_2026-12-31.md`
- `docs/architecture/FRONTEND_ARCHITECTURE.md`
- `docs/architecture/IMPLEMENTATION_ROADMAP_AND_DOMAIN_DECISIONS.md`
- `docs/architecture/IMPLEMENTATION_TASK_BREAKDOWN.md`
- `docs/architecture/POSTGRESQL_MIGRATION_PLAN.md`
- `docs/architecture/QUALITY_DOMAIN_AND_DATA_ARCHITECTURE.md`
- `frontend/.gitignore`
- `frontend/README.md`
- `frontend/index.html`
- `frontend/package.json`
- `frontend/src/App.tsx`
- `frontend/src/main.tsx`
- `frontend/src/styles.css`
- `frontend/tsconfig.json`
- `frontend/vite.config.ts`
- `infrastructure/compose/docker-compose.qep-postgres.yml`
- `scripts/dev/qep-postgres.sh`

No other paths are expected.

## 3. Acceptance procedure

Run the standard independent verifier against the exact target:

```text
/verify-commit cde0579bdf6a2a1a351657c44f5ac272a0f19e9c
```

Use the existing verifier's standard procedure. Do not duplicate its generic preflight/test steps in this contract.

The review is read-only:
- Do not modify, format, fix or generate tracked files.
- Do not stage, commit, push, create/switch branches or move Git refs.
- Do not modify or delete SQLite, JSON/JSONL, artifact or local workspace data.
- Do not start, stop, recreate or migrate the stable QEP deployment or its database.
- Do not start/stop the external RuoYi stack or modify `.workspace/ruoyi`.
- Do not execute the QEP PostgreSQL Compose service against any existing/stable data.
- Temporary ignored dependency/cache files required for verification are acceptable; do not commit them.

## 4. Required independent checks

### A. Backend dependency and URL boundary

- Confirm SQLAlchemy, Alembic and psycopg 3 are declared in the backend project dependencies.
- Confirm importing the persistence package does not open a database connection.
- Confirm missing `QE_DATABASE_URL` fails closed.
- Confirm SQLite and non-psycopg drivers are rejected.
- Confirm a valid `postgresql+psycopg` URL is accepted.
- Confirm engine creation is lazy and enables connection pre-ping.
- Confirm the database readiness helper executes only a read-only `SELECT 1`.

### B. Alembic schema

- Review `alembic.ini`, `migrations/env.py`, migration template and initial revision.
- Confirm Alembic requires an explicit `QE_DATABASE_URL`.
- Confirm initial `projects` table columns, primary key, unique source path, defaults and created-at index match SQLAlchemy Core metadata.
- Confirm upgrade from an empty PostgreSQL database succeeds.
- Confirm downgrade to base and re-upgrade succeeds.
- Check the GitHub Actions PostgreSQL migration job for the exact target commit.
- Do not infer that existing SQLite records have been migrated: this increment only creates the PostgreSQL schema foundation.

### C. PostgreSQL development Compose isolation

- Review `docker-compose.qep-postgres.yml` and `scripts/dev/qep-postgres.sh`.
- Confirm PostgreSQL has its own service, volume, network/project identity and configurable host port.
- Confirm it is separate from the existing RuoYi MySQL/Redis Compose file and does not reuse its data volume.
- Confirm the example configuration contains placeholders only, not real credentials.
- Compose configuration validation is read-only; do not start the service as part of this review unless the standard verifier explicitly provisions an isolated disposable test database.
- Do not run destructive volume removal commands.

### D. Frontend scaffold

- Confirm `frontend/` is an independent React/TypeScript/Vite application.
- Confirm direct versions align with the inspected AEW baseline: React 19, React Router 7, TypeScript 5.8 and Vite 6.
- Confirm Vite `/api` proxy target is configurable and does not expose database credentials.
- Confirm the app is only a foundation shell; do not treat placeholder copy as implemented System Testing or Acceptance Testing functionality.
- Run `npm install --no-package-lock` and `npm run build` from `frontend/` if network/dependency access is available.
- Check the GitHub Actions frontend-build job for the exact target commit.

Known non-blocking gap: the frontend lockfile, Vitest/Playwright setup, TanStack Query and shadcn/ui/Tailwind component foundation are not yet committed. They remain WP-12 follow-up tasks. Do not claim the frontend is fully productized.

### E. Legacy UI and stable-environment safety

- Confirm the existing `backend/quality-engine/src/api_discovery/web/` implementation is not deleted or modified in this increment.
- Confirm the existing `ProjectRegistry` runtime still uses its current SQLite implementation; the new PostgreSQL engine/migration is not wired as an automatic production fallback or startup migration.
- Confirm no data migration, database cutover, stable service restart, container operation or RuoYi operation is included.
- Confirm no automatic stable deployment/promotion is introduced.

### F. Documentation and task sequencing

- Confirm the integrated roadmap includes PostgreSQL, independent frontend, System Testing, Acceptance Testing, Evidence and Worker/Runtime stages.
- Confirm the old roadmap is explicitly superseded and does not retain a contradictory stage sequence.
- Confirm the task breakdown records dependencies and current WP-00/WP-10/WP-12 progress.
- Confirm PostgreSQL migration preserves relational/JSONB/filesystem boundaries and the rollback-after-new-writes caveat.
- Confirm frontend API contracts remain backend-owned and the legacy UI is reference-only until accepted retirement.

## 5. CI evidence

The target commit is associated with GitHub Actions run `52979745855`, completed successfully.

- Python test suite: **568 passed, 3 skipped**.
- PostgreSQL schema migrations: **success** — empty-database upgrade, migration head check, downgrade to base and re-upgrade all completed.
- React frontend typecheck/build: **success**.
- Overall workflow conclusion: **success**.

The run emitted a non-blocking GitHub Actions warning that `actions/checkout@v4` and `actions/setup-python@v5` use the deprecated Node.js 20 runtime. This should be addressed in a separate CI-maintenance task; it did not fail this run.

## 6. Final result

Return exactly one of PASS, PASS_WITH_WARNINGS, FAIL or BLOCKED, with:
- exact target SHA;
- CI job conclusions;
- verifier/test evidence;
- any migration, security, compatibility or frontend build findings;
- explicit statement that no stable environment or existing user data was changed.

The repository owner makes the final acceptance decision. After this foundation increment is accepted, the next implementation work is the PostgreSQL repository/unit-of-work boundary and Project Registry migration in an isolated test environment, followed by bounded migration of JSON business repositories.

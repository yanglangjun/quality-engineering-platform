# ADR-003: PostgreSQL Persistence and Migration Tooling

- Status: Accepted for implementation
- Date: 2026-12-31
- Scope: QEP backend persistence modernization
- Related: [QEP Persistence Architecture](PERSISTENCE_ARCHITECTURE.md)

## Context

The current backend uses Python 3.11+ and synchronous service/repository code. The Project Registry uses Python's standard-library `sqlite3`; other business domains use atomic JSON/JSONL repositories. There is no existing ORM or schema migration framework.

The target is an independently deployed PostgreSQL database with explicit schema evolution, transaction boundaries, uniqueness/foreign-key constraints, idempotency and append-only audit events. The migration must not require a broad async rewrite or move artifact bytes/source workspaces into the database.

## Decision

Adopt:

- **SQLAlchemy 2.x Core** as the PostgreSQL SQL execution and transaction abstraction.
- **Alembic** for versioned, reviewable schema migrations.
- **psycopg 3** as the PostgreSQL driver.
- A synchronous connection/transaction model for the initial migration, matching the existing synchronous backend.
- Explicit repository and unit-of-work boundaries. Domain services must not import database-driver APIs directly.
- PostgreSQL integration tests against an isolated database in CI and local development.

Use SQLAlchemy Core rather than making ORM-mapped domain objects the required architecture. Domain entities/value objects remain independent of persistence; repositories map rows to domain records. ORM mapping may be introduced only for a demonstrated need and must not become a second persistence style.

## Rationale

- Alembic supplies deterministic, versioned schema evolution; ad hoc startup-time DDL is insufficient for the new platform.
- SQLAlchemy Core provides parameterized SQL, transaction management, connection pooling and database portability without forcing domain objects into ORM lifecycle semantics.
- psycopg 3 is the direct PostgreSQL driver and avoids a second driver abstraction.
- Synchronous access minimizes disruption to the current backend and keeps concurrency semantics explicit.
- A repository/unit-of-work boundary permits existing JSON repository consumers to migrate in bounded slices.

## Consequences

- Add SQLAlchemy 2.x, Alembic and psycopg 3 to backend dependencies with pinned compatible ranges and a committed lock/resolution strategy.
- Configure database URLs through environment variables; never commit credentials.
- Alembic migrations are explicit deployment artifacts. Application startup may validate schema readiness but must not silently run destructive migrations.
- Use PostgreSQL integration tests for constraints, transaction isolation, concurrency, JSONB behavior and migrations; SQLite in-memory tests are not accepted as a substitute for PostgreSQL semantics.
- Keep JSONB limited to bounded/versioned payloads and use relational tables for identity, state, relationships, audit and idempotency.
- Do not introduce async SQLAlchemy or a second ORM/driver in the initial modernization.

## Alternatives considered

### Direct psycopg 3 + handwritten SQL migrations

Smaller dependency footprint, but would require the project to own more connection/transaction/repository boilerplate and a migration runner. Rejected for the current scope because the migration touches multiple persistence domains and requires a disciplined schema history.

### SQLAlchemy ORM + Alembic

Provides object mapping but risks coupling existing dataclasses/value objects and lifecycle code to ORM sessions. SQLAlchemy Core is sufficient and keeps domain models independent.

### Keep SQLite and add PostgreSQL later

Rejected because it postpones the data ownership, concurrency and migration boundary until after new product domains depend on the old storage model.

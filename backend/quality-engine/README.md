# QEP Backend

The backend owns project registration, confirmed requirement versions, immutable verification tasks, PostgreSQL persistence, task dispatch, execution result ingestion, and human acceptance decisions.

## Runtime

- Python 3.11+
- PostgreSQL
- Alembic migrations

Configure `QE_DATABASE_URL`, `QE_ALLOWED_PROJECT_ROOTS`, `QE_PLATFORM_DATA_ROOT`, `QE_COLLABORATION_TASK_INBOX`, `QE_HOST`, and `QE_PORT`.

Install the package and dependencies, apply Alembic migrations, then run `qep-web`.

All business records are stored in PostgreSQL. The shared task Inbox is a transport boundary for qe-monitor; it is not a second database.

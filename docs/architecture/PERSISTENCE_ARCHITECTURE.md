# QEP Persistence Architecture

## Authority

PostgreSQL is the authoritative store for all QEP business records. Filesystem or object storage holds large immutable artifacts; it does not define task state or business truth.

## Persisted entities

- Projects and repository bindings.
- Requirements and immutable RequirementVersions.
- VerificationTasks and immutable RequirementSnapshots.
- CodeChange metadata and Diff content or immutable artifact references.
- VerificationRuns and attempt sequence.
- Append-only task/run events.
- Evidence metadata and content digests.
- Immutable VerificationReports.
- Append-only HumanDecisions.

## Transaction boundaries

- Confirming a requirement version updates its confirmation state once; the confirmed content and digest are immutable.
- Creating a VerificationTask persists the task identity and immutable snapshots before dispatch.
- Dispatch uses a transactional outbox or an equivalent recoverable delivery record so a database commit cannot silently lose the task.
- Incoming events are idempotent by event identity and ordered by task/run sequence.
- A retry creates a new VerificationRun and never overwrites an earlier run or report.
- Human decisions are append-only and reference the exact report.

## Artifact storage

Diffs, raw logs, test reports, screenshots, and other large evidence may be stored outside PostgreSQL. Each artifact record stores:
- stable artifact ID;
- project, task, and run identity;
- media/content type and size;
- SHA-256 digest;
- immutable storage key;
- creation time and retention metadata.

The database stores the artifact metadata and digest. A report must not rely on an unverified mutable file path.

## Integrity and recovery

- Foreign keys enforce project/task/run relationships.
- Unique constraints enforce task identity, run attempt numbering, event identity, and artifact identity.
- State transitions are validated by application rules and database constraints where practical.
- Event ingestion is idempotent and sequence-aware.
- Outbox delivery is retryable.
- Database backups and artifact backups must be recoverable as a consistent set.

## Technology rules

Use PostgreSQL JSONB for structured snapshots and report payloads where appropriate, relational columns for identities and queryable state, Alembic for schema evolution, and explicit transactions for multi-entity changes. PostgreSQL is used consistently across development, integration tests, and production.

# Verification Task Deployment

QEP and qe-monitor exchange immutable verification tasks, append-only events, evidence metadata, and structured reports through the configured local task transport.

## QEP responsibilities

QEP validates a confirmed requirement version, resolves the registered project repository, verifies the base and target Commit SHAs, computes the Diff, stores the immutable task in PostgreSQL, and dispatches the versioned task document.

## qe-monitor responsibilities

qe-monitor validates the task schema and all digests, fetches the exact commits, recomputes the Diff, prepares an isolated checkout at target_commit_sha, runs the configured external Claude Code executor, and returns events and a structured report.

## Task identity

The task binds project_id, task_id, repository_url, base_commit_sha, target_commit_sha, requirement_snapshot, code_change, and task_sha256. The requirement and Diff snapshots are immutable.

The task contains no user-authored acceptance_prompt, test plan, test scope, or test cases. Execution instructions are maintained internally by the execution adapter.

## Deployment invariants

- QEP and qe-monitor use the same absolute Inbox path.
- The Inbox is accessible only to the QEP service identity and qe-monitor service identity.
- The execution engine runs as a dedicated unprivileged account.
- Provider credentials are injected by the service manager and are not included in task files or reports.
- Task inputs are immutable; events are append-only.
- Each retry uses a new run_id.
- Execution status and verification verdict are distinct.
- Final acceptance remains a QEP user decision.

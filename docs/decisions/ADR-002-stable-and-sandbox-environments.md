# ADR-002: Stable QEP and Persistent Per-Repository Test Sandboxes

- Status: Accepted
- Date: 2026-12-31
- Decision owners: Project owner

## Context

QEP has completed its MVP and is the default quality platform for testing subsequent backend projects. QEP must also be able to test a newer, potentially defective revision of itself.

The running QEP instance is the stable management environment. A test must never update, restart, or otherwise destabilize that instance. Testing a new QEP revision therefore means that the stable QEP instance tests a separate QEP instance in an isolated sandbox.

The same model applies to other managed repositories such as RuoYi-Vue. To reduce setup time, a repository's sandbox is persistent and reused across test tasks rather than created and destroyed for every run.

## Decision

### 1. Stable environment and test environment are separate

- Exactly one stable QEP deployment provides the management UI and API.
- The stable deployment runs only a specific version that has passed the required automated backend tests and the owner's manual acceptance.
- The stable deployment is not a test target for its own test tasks. It must not be pulled, rebuilt, restarted, or modified by an automated test workflow.
- Each managed source repository has a separate test sandbox. When QEP tests itself, the target is the sandbox instance, never the stable instance.
- A defect in the source repository's `main` branch is acceptable during development; it must not affect the stable deployment.

### 2. Backend testing is the current scope

QEP currently manages backend quality verification, including applicable source analysis and API/function tests. Frontend interaction, visual behavior, and browser-based user acceptance remain manual responsibilities of the project owner. Do not expand this scope into automated frontend interaction testing without a separate decision.

### 3. Release is a human-controlled operation

- Automated test success is evidence, not deployment authorization.
- The tested revision is identified by its full immutable Git commit SHA, not merely by a branch name.
- The owner reviews the automated evidence and performs the manual acceptance, including frontend interaction checks where applicable.
- Only the owner may decide to promote an accepted revision to the stable QEP deployment.
- Promotion is a separate manual operation. Test-task execution, Claude verification, and a green report must never trigger it automatically.

### 4. One persistent sandbox per source repository

- Each managed Git repository maps to one persistent sandbox under `/var/lib/qe-monitor/repos/`.
- qe-monitor is the only automation identity authorized to clone/pull/fetch/checkout source code and initialize the repository's test containers.
- The sandbox's source working directory is reused. Tests and service restarts use the code checked out in that directory; do not create a fresh clone or a task-specific duplicate sandbox for each run.
- A task must specify the exact target commit. qe-monitor may fetch remote objects as needed, then check out that exact commit in the repository's existing directory.
- Tasks targeting the same repository are serialized so a checkout or restart cannot change the code while another task is using it.
- Once initialized, containers and their persistent data are retained. Automated workflows must not remove containers, Compose projects, volumes, or repository directories.
- Destruction and deliberate cleanup are manual WSL administrator operations only.

The concrete repository key/path mapping and container lifecycle rules are defined in the qe-monitor repository's `qe-monitor/docs/repository-sandbox-management.md`.

## Required isolation

A sandbox must not share mutable runtime resources with the stable deployment or another repository's sandbox. At minimum, isolate:

- container names / Compose project identity;
- host ports and service endpoints;
- databases, named volumes, and test data;
- environment files, secrets, and runtime configuration;
- process lifecycle and logs.

A sandbox restart must operate only on the containers configured for that repository and must use the source tree under `/var/lib/qe-monitor/repos/`. A successful restart command is not sufficient evidence of readiness; the sandbox must pass its configured health check before tests begin.

## Responsibilities

| Component | Responsibility |
|---|---|
| Stable QEP | Create and track test tasks, select repository and exact commit, run backend quality checks against the sandbox endpoint, and present evidence. |
| qe-monitor | Own automated source checkout and sandbox initialization/reuse/restart operations under its dedicated Linux identity; report environment status and diagnostics. |
| Test sandbox | Run the selected source revision and its isolated dependencies. It may fail or be restarted without affecting stable QEP. |
| Project owner | Perform frontend/manual acceptance, decide whether a revision is accepted, manually promote it to stable QEP, and manually destroy sandboxes when desired. |

## Consequences

Positive:
- Testing QEP cannot take down the stable QEP management service.
- One persistent sandbox per repository avoids repeated container initialization and reduces test setup time.
- The same model supports QEP and other backend repositories without making QEP responsible for their deployment internals.
- A known-good stable version remains available even when `main` is defective.

Trade-offs:
- Persistent containers and volumes consume disk and other resources until manually cleaned up.
- Reusing a sandbox requires per-repository task serialization and exact-commit tracking.
- Ports, database state, and configuration must be managed separately for every repository.
- Manual promotion is intentionally slower than automatic deployment, in exchange for production stability.

## Guardrails

- Never let a test task operate on the stable QEP deployment.
- Never infer the target revision from the latest branch head after task creation; retain the task's exact SHA.
- Never automatically destroy a sandbox or its volumes, including after test failure or task cancellation.
- Never automatically promote a test result to stable QEP.
- Keep the current frontend manual-acceptance boundary unless the owner explicitly changes it.
- Treat this ADR as the target architecture. Existing code is not assumed to implement every requirement until the relevant implementation and acceptance checks are complete.

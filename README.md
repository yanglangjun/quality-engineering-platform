# Quality Engineering Platform

QEP is a software quality verification platform. It binds confirmed business requirements to exact code changes, dispatches immutable verification tasks to an external execution engine, and stores evidence-backed results for human acceptance.

## The two business inputs

1. **Confirmed requirement and acceptance criteria** — a versioned, immutable requirement snapshot.
2. **Code change Diff** — generated from a repository and a full base/target Commit SHA pair.

Users confirm the requirement and acceptance criteria, then select the code change to verify. QEP creates the immutable task, and the external Claude Code executor derives verification scope from the requirement snapshot and Diff, runs suitable checks, collects evidence, and returns a structured report.

## Product flow

`Confirmed Requirement → RequirementSnapshot`

`Repository + Base SHA + Target SHA → CodeChange / Diff`

`RequirementSnapshot + CodeChange → VerificationTask → VerificationRun`

`VerificationRun → qe-monitor → Claude Code → Evidence + VerificationReport → QEP`

`VerificationReport → HumanDecision`

## System boundaries

- **QEP** owns the product, domain model, PostgreSQL business records, task protocol, lifecycle, evidence, reports, and human acceptance.
- **qe-monitor** is QEP's internal execution engine. It has no independent product roadmap; it consumes QEP tasks, prepares isolated workspaces, invokes Claude Code, and returns events and reports.
- **Claude Code** is the external test executor. It derives checks from requirement and Diff context.
- **GitHub Actions** runs deterministic automated checks.
- **PostgreSQL** is the authoritative business database.

QEP does not embed a model client, model inference service, general Agent Runtime, or chat UI.

## Repository guide

- [Product and Domain Specification](docs/PRODUCT_SPECIFICATION.md)
- [Product Requirements](docs/PRD.md)
- [System Architecture](docs/architecture/ARCHITECTURE.md)
- [Persistence Architecture](docs/architecture/PERSISTENCE_ARCHITECTURE.md)
- [Development Guide](docs/development/DEVELOPMENT.md)
- [Verification Task Deployment](docs/development/VERIFICATION_TASK_DEPLOYMENT.md)

## Core acceptance conditions

- Only confirmed requirement versions can be used to create verification tasks.
- Every task binds full base/target SHAs and a deterministic Diff.
- Task input, events, evidence, and reports are immutable or append-only as appropriate.
- Execution status and verification verdict are distinct.
- No criterion passes without supporting evidence.
- Every retry creates a new Run.
- Only the user makes the final acceptance decision.

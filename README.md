# Autonomous Quality Engineering System

An open-source Autonomous Quality Engineering System. Its long-term direction combines a deterministic quality engine, bounded AI agents, evidence-backed engineering knowledge, independently evaluated strategies, and human authorization and governance. Current implementation status remains narrower and is documented separately.

> **Product direction:** Quality Engineering establishes trustworthy facts; Quality Experience captures evidence-backed work; Quality Knowledge turns validated experience into reusable knowledge; Quality Intelligence evaluates and improves strategies under human and policy governance.

## Current adopted product direction

QEP is now defined as a **Commit-Driven Quality Engineering** platform: code changes are the entry point; System Testing discovers technical problems and establishes diagnostic evidence; Acceptance Testing evaluates Feature completeness against explicit criteria. Commit is the immutable trigger and traceability unit, Feature is the acceptance unit, Test Scenario is the execution unit, and Evidence supports every conclusion.

The product is not centered on exhaustive API discovery or traditional API test management. HTTP, source analysis, database queries, messaging, logs, traces and test commands are supporting techniques. Runtime interactions may be collected during selected scenarios; an unobserved endpoint is not automatically a defect, and HTTP 2xx is not proof of business success.

See [Product Direction: Commit-Driven System and Acceptance Testing](docs/product/PRODUCT_DIRECTION_SYSTEM_AND_ACCEPTANCE_TESTING.md) and [Commit-Driven Quality Engineering Architecture](docs/architecture/COMMIT_DRIVEN_QUALITY_ARCHITECTURE.md).

## Why this platform

A code change can pass compilation and unit tests while still introducing integration defects, breaking system behavior or leaving a business feature incomplete. QEP provides two complementary quality views: System Testing finds technical problems and gathers evidence to guide diagnosis; Acceptance Testing determines whether Features satisfy explicit business and product criteria.

The platform is responsible for:
- Binding each quality campaign to a project and immutable full Commit SHA.
- Understanding changes and relating Commits to Features without assuming a one-to-one mapping.
- Planning risk-based System Testing and Feature-oriented Acceptance Testing.
- Executing business scenarios and technical checks through controlled infrastructure.
- Collecting deterministic observations and preserving evidence provenance.
- Separating technical Findings, AI diagnostic hypotheses, acceptance evaluations and human UAT decisions.
- Reporting quality scope, confirmed results, uncertainty and unverified areas.

AI capabilities are replaceable collaborators. They can analyze quality context, propose risk assessments and test designs, and help diagnose failures. AI-generated conclusions are not execution results: the platform validates structured outputs, and only actual execution plus deterministic result processing can establish test outcomes.

## Manual Claude independent verification

QEP can dispatch a manual, exact-commit review task to the separate local qe-monitor service through a shared filesystem inbox. The task carries a repository URL, branch, full Commit SHA and immutable prompt snapshot/hash. qe-monitor validates the repository/branch relationship and checks out the exact SHA before running the read-only Agent SDK.

The result is persisted as a project/revision-linked **IndependentVerificationRecord** with the task lifecycle, Agent verdict, report, findings, evidence and append-only human acceptance decisions. It is intentionally separate from reusable TestScenario/TestCase assets and from P5 platform-executed VerificationRun/TestCaseResult/TestReport records. A Claude PASS or PASS_WITH_WARNINGS is not proof that a platform test case ran or passed.

Configure QEP and qe-monitor with the same absolute `QE_COLLABORATION_TASK_INBOX`. QEP record storage is configured by `QE_VERIFICATION_RECORD_ROOT`; P5 artifact storage uses `QE_VERIFICATION_ARTIFACT_ROOT` (default: `QE_VERIFICATION_ROOT/artifacts`). See [Manual Claude Task Deployment](docs/development/CLAUDE_TASK_INBOX_DEPLOYMENT.md) for event/report schemas, permissions and operational checks.

## Product workflow

Project + full Commit SHA → change understanding and Feature mapping → System Testing plan + Acceptance Testing criteria/scenarios → controlled execution → observations and evidence → System Findings + Feature acceptance evaluations → engineering/business review. System Testing may run before, during or after acceptance scenarios; both domains share execution and evidence infrastructure while retaining separate purposes and verdicts.

## Initial implementation scope

The first implementation remains a focused, backend-oriented single-project workflow, using the RuoYi Spring Boot 3 fixture where useful. Existing Java API/DTO discovery, source evidence and schema relationships are retained as supporting technical-context capabilities, not as the product's mandatory entry point or primary value proposition. The product direction is to add commit-bound System Testing and Feature-oriented Acceptance Testing incrementally. The new frontend scaffold is under `frontend/`; the legacy UI is reference-only. Frontend interaction and visual acceptance remain manual unless separately approved.

The PostgreSQL foundation now has an isolated development Compose service, separate from the RuoYi MySQL/Redis stack. Copy `.env.example` to `.env`, change `QEP_POSTGRES_PASSWORD`, then start it with `bash scripts/dev/qep-postgres.sh up -d --wait qep-postgres`. The service is isolated from the stable deployment; schema evolution and any stable-environment promotion remain separately gated work.

## Architecture principles

1. **Facts before inference.** Preserve source-backed quality assets and evidence; distinguish facts, unknowns, and AI hypotheses.
2. **AI is replaceable.** Do not bind core workflows or data models to one model vendor, coding agent, or prompt format.
3. **The platform owns formal verification.** Platform-managed tasks, execution, result validation, and persistence are the authoritative quality record.
4. **Real results only.** Never mark a test passed because an AI agent says so. Parse actual test results and distinguish assertion failures from infrastructure errors.
5. **Traceability by default.** Relate project revisions, assets, test cases, runs, findings, reports, and artifacts.
6. **Human review at meaningful boundaries.** Require review for ambiguous extraction, material risk decisions, and quality policy changes.
7. **Start narrow.** Implement Java Spring Boot first; expand languages and execution backends only after the core workflow is reliable.
8. **Vertical delivery.** A functional product increment is not complete until its frontend is connected to real backend behavior and passes browser-level and backend acceptance.

## Current implementation status

The current implementation is broader than the original discovery-only baseline. Implemented backend capabilities include Java API/DTO discovery, D2 relationships, D3 revisioned snapshots and diffs, P3 AI analysis/proposals, P4 test assets, P5 execution/result foundations, and P6 quality-governance/repair service layers.

Implementation does not imply that every capability is exposed through the browser. The currently deployed/implemented legacy frontend remains the HTML/JavaScript application under `backend/quality-engine/src/api_discovery/web/`; execution launch is not available in that legacy UI, and P6 governance/repair workflows are not yet exposed as complete Web journeys. The adopted modernization target is a standalone React frontend under the repository-root `frontend/` directory. The legacy UI is frozen as historical/reference material and will not receive new product workflows; it will be retired only after corresponding React workflows are accepted.

The current exact-SHA implementation inventory, browser/backend mapping, storage inventory, and evidence limitations are maintained in [Implementation Baseline](docs/IMPLEMENTATION_BASELINE.md). Status terms distinguish Planned, Specified, Implemented, CI Verified, Independently Accepted, and Productized.

## V1 local project workspace

V1 introduced the local project workspace. The V2.2 onboarding upgrade changes the primary user workflow to Git-based project creation: existing local RuoYi is initialized as a built-in project, while new projects are cloned from a remote Git URL at a user-selected test branch. Project metadata and the selected branch can be edited later.

Install the package, configure trusted project roots, and start the service:

```bash
python -m pip install -e ".[dev]"
export QE_ALLOWED_PROJECT_ROOTS="/absolute/path/to/workspaces"
export QE_DATABASE_URL="postgresql+psycopg://qep:change-me@127.0.0.1:5433/qep"
# Apply the schema explicitly before starting the service.
(cd backend/quality-engine && alembic upgrade head)
# Optional: explicitly identify the already-cloned built-in RuoYi project.
export QE_BUILTIN_PROJECT_PATH="/absolute/path/to/workspaces/ruoyi"
qe-platform-web
```

Open http://127.0.0.1:8765. Existing RuoYi can be marked as a built-in project through `QE_BUILTIN_PROJECT_PATH` (or automatically detected as `ruoyi` beneath the first allowed root / an existing RuoYi-Vue registration). New UI registrations use Git Clone and require a selected remote branch. Clones are stored beneath the first configured allowed root in `clones/`. Project records are stored in the independent PostgreSQL database configured by `QE_DATABASE_URL`; filesystem-backed quality assets and collaboration inboxes default beneath `QE_PLATFORM_DATA_ROOT` (`.workspace/platform`). `QE_QUALITY_ASSET_ROOT`, `QE_HOST`, and `QE_PORT` override their respective defaults. The former `QE_PROJECT_DATABASE` SQLite file is legacy historical data only; it is not opened by the application and is not imported into the next-generation system. The server binds to localhost by default. Do not expose this initial single-user service to an untrusted network. Discovery is read-only; cloning writes only into the platform-managed clone directory. Git URLs must not embed credentials; configure HTTPS/SSH credentials in the local Git environment.


## V2.2 Git project onboarding and metadata management

The project workspace supports:
- Built-in registration of the already-cloned RuoYi repository.
- Remote Git Clone for new projects, with remote branch discovery and mandatory test-branch selection during registration.
- A project-bound test branch used by subsequent quality discovery; each snapshot still records its exact Git commit SHA.
- Standard language/framework dictionaries with dependent selection and server-side validation.
- Editable project name, technology metadata, notes, and test branch. Branch switching requires a clean worktree.
- Project technology detection from repository manifests, with manual correction available.

See [V2.2 Git Project Onboarding](docs/product/V2_2_GIT_PROJECT_ONBOARDING.md).

## V2 quality asset workspace

V2 adds a real browser workflow over the existing Java/Spring source discovery, DTO/schema relationship, immutable snapshot, and deterministic revision-diff capabilities:

- Run read-only Tree-sitter discovery against the registered project's current clean Git revision.
- Browse discovered Spring MVC APIs and Java DTO/schema assets.
- Inspect field validation/Jackson metadata, source Evidence, API permissions, and API/schema relationships.
- Persist project-scoped immutable quality snapshots and compare two revisions with structured changes and impact paths.
- Reject dirty worktrees and a checkout that differs from the project's configured test branch so source changes cannot be incorrectly attributed to a committed revision. Discovery never builds or executes the registered project.
- V2.1 acceptance remediation addresses the reported Evidence line assertion, legacy `Jave` metadata, typed relationship navigation, structured constraint display, field-level Evidence, required-field inference, and Jackson annotation visibility.

The quality asset workspace is available from each project's detail page. See [V2 Quality Asset Workspace](docs/product/V2_QUALITY_ASSET_WORKSPACE.md) for its workflow, API, storage, and safety contract.

## Product architecture and engineering stages

The long-term target architecture contains three core systems—Quality Engineering, Quality Knowledge and Quality Intelligence—organized through eight logical layers inside a modular monolith initially. Quality Experience is the evidence-backed foundation between engineering execution and trusted knowledge. These target systems are not all implemented today.

The integrated modernization roadmap is now the active implementation sequence. The PostgreSQL foundation and Project Registry PostgreSQL implementation are established. Under ADR-004, the next-generation system starts from an empty business database; historical SQLite/JSON/JSONL records are not imported. The independent React frontend scaffold is established under `frontend/`. System Testing and Acceptance Testing vertical slices follow the persistence and API foundations. The legacy HTML/JavaScript UI remains frozen as a reference and is retired only after accepted React workflows replace it.
- [ADR-005 — P1 Persistence Implementation Decisions](docs/architecture/ADR-005-p1-persistence-implementation-decisions.md)

See [Integrated Architecture Implementation Roadmap](docs/architecture/IMPLEMENTATION_ROADMAP_AND_DOMAIN_DECISIONS.md), [Modernization Baseline Audit](docs/architecture/BASELINE_AUDIT_2026-12-31.md), [PostgreSQL Tooling ADR](docs/architecture/ADR-003-postgresql-persistence-tooling.md), [Implementation Task Breakdown](docs/architecture/IMPLEMENTATION_TASK_BREAKDOWN.md), [Frontend Architecture](docs/architecture/FRONTEND_ARCHITECTURE.md), [Persistence Architecture](docs/architecture/PERSISTENCE_ARCHITECTURE.md), [No Historical Data Migration ADR](docs/architecture/ADR-004-no-historical-data-migration.md), [PostgreSQL Foundation Plan](docs/architecture/POSTGRESQL_MIGRATION_PLAN.md), [Quality Domain and Data Architecture](docs/architecture/QUALITY_DOMAIN_AND_DATA_ARCHITECTURE.md), [Engineering Upgrade Roadmap](docs/ENGINEERING_UPGRADE_ROADMAP.md), [Implementation Baseline](docs/IMPLEMENTATION_BASELINE.md), [Storage Migration Baseline](docs/STORAGE_MIGRATION_BASELINE.md), and [Product Delivery Plan](docs/PRODUCT_DELIVERY_PLAN.md).

## Quality governance

- P6.1 deterministic quality gates evaluate validated persisted run evidence and persist immutable, policy-versioned decisions.
- P6.2 quality history and revision comparison provide read-only project/policy-scoped history, pass-rate and outcome deltas, and shared-case regression/improvement signals.
- P6.3 finding lifecycle provides run/revision/case/evidence-linked findings with append-only actor-attributed audit events, acknowledgement, resolution, reopening, and optimistic version checks.

## Repair traceability

- P6.4 repair task drafts preserve finding version and evidence provenance, with confirmed facts kept separate from hypotheses.
- P6.5 links immutable repair task records to fix commit identities and persisted regression quality-gate evaluations. Only a passed gate is a successful verification; findings remain human-resolved.
- P6.6 adds auditable claim, progress, blocked/resumed, review, and regression-backed verification workflow events (independently verified and frozen at `7a1ffc165141c719f1a4dca83e273152d759f4ae`). Task verification does not resolve the source finding.
- P6.7 hardens workflow invariants at the repository boundary so direct persistence calls cannot bypass required explanations for blocked work or requested changes (independently verified and frozen at `da7fca7fe5c0778b1c51a6171abf13ee13869e64`).
- P6.8 introduces read-only, project-scoped repair operations summaries and deterministic duration/quality feedback derived from immutable workflow, Finding, fix, and regression records (independently verified and frozen at `e0e2cef97116919824c90b908f9e39caa4a1f626`).
- P6.9 adds a read-only revision feedback timeline that combines the latest policy-specific quality-gate result with current Finding state, Finding reopen history, repair workflow state, and recorded regression decisions (independently verified and frozen at `dbd48d1211406fd27767c0d8c044775fad2e6117`).
- P6.10 defines a provider-neutral CI status contract for persisted quality-gate decisions, with stable conclusions, exit codes, policy snapshots, and auditable run/revision provenance (independently verified and frozen at `bdb8ac343e822dc5279ee69c823e79caa95eeab8`).
- P6.11 adds a provider-neutral command-line consumer that emits the persisted status payload as JSON and propagates the quality decision through process exit codes.

## CI quality-gate status CLI

After installing the package, a CI job can read an existing persisted evaluation without re-running the quality gate:

```bash
qe-quality-gate-status --run-id RUN_ID --repository .workspace/verification
```

The command writes the versioned JSON payload to stdout and returns exit code 0 (`passed`), 1 (`failed`), or 2 (`inconclusive`). Missing or invalid persisted evidence returns 3 and writes a diagnostic to stderr. Policy identity and all thresholds can be supplied explicitly with the corresponding `--policy-*` and limit flags. The command is read-only; it does not evaluate runs or mutate verification records.

## Repository collaboration and acceptance

The single-branch collaboration handoff is defined in [WORKFLOW.md](WORKFLOW.md). [ACCEPTANCE.md](ACCEPTANCE.md) is a historical contract for the WP-10/WP-11 PostgreSQL Project Registry cutover and must not be reused as the current round contract. Current acceptance tasks are issued against each exact target SHA through the qe-monitor collaboration handoff. Independent Claude Code reports and the reusable report template are stored in [reports/](reports/README.md). Claude performs read-only verification and returns its report through the collaboration workflow; it does not modify, commit or push repository files. Pushes to `main` are serialized, and CI evidence must be checked against the exact commit SHA under review.

## Development and verification

Each functional product slice is verified against its exact commit. The repository's external developer verification workflow is read-only and validates platform development commits; it is not the product execution engine. Product acceptance additionally requires real browser workflows connected to the platform APIs, relevant backend tests, and real integration checks where applicable.

The development verification cadence is layered: run the L1 quick check for each code commit, execute relevant L2 integration profiles at coherent batch boundaries, and reserve L3 independent Claude Code acceptance for complete product slices and high-risk changes. See [Development Verification Strategy](docs/development/VERIFICATION_STRATEGY.md).

See:
- [Platform architecture](docs/architecture/PLATFORM_ARCHITECTURE.md)
- [Autonomous Quality Engineering target architecture](docs/architecture/AUTONOMOUS_QUALITY_ENGINEERING_ARCHITECTURE.md)
- [Quality domain and data architecture](docs/architecture/QUALITY_DOMAIN_AND_DATA_ARCHITECTURE.md)
- [Quality execution architecture](docs/architecture/QUALITY_EXECUTION_ARCHITECTURE.md)
- [AI quality engineer design](docs/architecture/AI_QUALITY_ENGINEER.md)
- [API asset specification](docs/architecture/API_ASSET_SPECIFICATION.md)
- [Roadmap](docs/ROADMAP.md)
- [Integrated Product Delivery Plan](docs/PRODUCT_DELIVERY_PLAN.md)

## Repository principles

- Keep the system under test independent and read-only during discovery.
- Prefer verifiable increments over speculative abstractions.
- Keep formal records structured; reports and logs are evidence artifacts, not the sole source of truth.
- Never describe planned functionality as implemented.
- Keep secrets out of source control and execution artifacts.

## License

MIT. See [LICENSE](LICENSE).

## Repository layout and Git strategy

This project uses a folder-partitioned **Monorepo**: the web application, Python backend, shared API contracts, examples, infrastructure, scripts, tests, and documentation evolve in one repository. Cross-layer product slices are committed and independently verified as one exact SHA on `main`.

RuoYi remains an external system under test in its own upstream repository. This repository keeps only bootstrap/runtime/integration scripts and configuration; the external checkout is not committed as platform source and must be pinned to a recorded commit for reproducible acceptance.

See [Repository Structure](docs/REPOSITORY_STRUCTURE.md) and [ADR-001: Monorepo Strategy](docs/decisions/ADR-001-monorepo-strategy.md) for directory ownership, migration rules, and the Git decision.

## Local RuoYi integration environment

The RuoYi system under test remains an external, read-only checkout pinned to commit `72973e0687b1aa371c942cc7d7727c2f4d5635ce`. Bootstrap it with `bash scripts/integrations/ruoyi/bootstrap.sh`, start MySQL/Redis with `bash scripts/dev/start-infra.sh`, and start the application with `bash scripts/integrations/ruoyi/start.sh`. The Compose definition and Dockerfile live under `infrastructure/compose/` and `infrastructure/docker/`; use `bash scripts/dev/compose.sh` for Compose commands so paths and the root `.env` resolve consistently. See [Local Docker Environment](docs/DOCKER_ENVIRONMENT.md) and [System Under Test Baseline](docs/TARGET_BASELINE.md).


## Repository collaboration and independent acceptance

Development and Claude verification use a qe-monitor-driven handoff. ChatGPT commits implementation changes to public `main`, publishes exact-SHA acceptance tasks to the private collaboration repository, qe-monitor dispatches Claude and returns its local report, and the repository owner explicitly triggers report review and authorizes continuation.

See [Automated Repository Collaboration Workflow](docs/REPOSITORY_AUTOMATION_WORKFLOW.md), [Repository Collaboration Workflow](WORKFLOW.md), [Claude Verification Rules](CLAUDE.md), and [Durable Project Context](PROJECT_CONTEXT.md). The private collaboration repository and qe-monitor contract remain authoritative for concrete task/report transport schemas and paths; do not guess those details.

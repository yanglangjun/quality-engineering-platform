# AI-Driven Software Quality Engineering Platform

An open-source, AI-driven software quality engineering platform. It builds a trustworthy, versioned model of software quality assets, uses AI to analyze change risk and design tests, and closes the loop through platform-managed verification execution, structured results, evidence, and quality governance.

> **Product direction:** quality assets are the foundation; change impact and risk are the core; AI is the intelligent engineering assistant; real execution and traceable results close the loop.

## Why this platform

Traditional API test tooling often starts with manually written test cases and an execution runner. This platform starts earlier: it continuously discovers and relates the facts that tests depend on.

The platform is responsible for:
- Discovering and maintaining API, DTO/schema, test, version, and evidence assets.
- Tracking revisions and explaining what changed and what may be affected.
- Managing reusable, reviewable test scenarios and cases with explicit API/schema/risk traceability.
- Creating and scheduling verification runs.
- Executing tests through controlled execution infrastructure.
- Validating, storing, and reporting real execution results and evidence.
- Supporting quality gates, history, findings, evidence-backed repair tasks, auditable repair workflows, fix-commit links, and regression verification traceability.

AI capabilities are replaceable collaborators. They can analyze quality context, propose risk assessments and test designs, and help diagnose failures. AI-generated conclusions are not execution results: the platform validates structured outputs, and only actual execution plus deterministic result processing can establish test outcomes.

## Product workflow

Project and revision → quality asset discovery → asset relationships → version diff and impact analysis → AI-assisted risk analysis and test design → reviewed test assets → platform-managed execution → structured results and evidence → quality governance.

## Initial product scope

- Initial system under test: Java Spring Boot projects, validated against the RuoYi Spring Boot 3 fixture.
- Initial quality surface: Spring MVC APIs, DTOs, request/response schemas, validation and serialization rules, and source evidence.
- Initial users: test developers, backend developers, and engineering leads.
- Initial delivery: a focused, explainable single-project workflow delivered through incremental, end-to-end web capabilities. Each functional slice includes its real frontend workflow and required backend behavior in one commit and one independent acceptance unit.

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

Implemented and verified in the current development baseline:
- Technology-neutral API discovery core, adapter protocol, registry, dispatcher, and normalization boundary.
- Java Tree-sitter Spring MVC Controller discovery, including API lifecycle/deprecation metadata.
- Java DTO/schema discovery, including declared fields, source-backed parent references, validation/Jackson metadata, and Evidence.
- Effective inherited schema projection and API/DTO relationship discovery.
- Immutable revision-bound quality snapshots, semantic fingerprints, structured diffs, and deterministic impact analysis.
- P4 test asset management: TestScenario/TestCase models, declarative steps/assertions, concurrency-safe JSON persistence, and deterministic API/schema/risk coverage analysis (independently verified: 68 tests passed; frozen at `fd2bea29110b039d06694151156e9987955646f1`).

Implemented and independently verified; P5.1 and P5.2 are frozen:
- P5.1 execution foundation: validated execution requests, Executor contract, and trusted LocalProcessExecutor with bounded streaming output, timeout, cancellation, process-group cleanup, and structured process outcomes (independently verified: 80 tests passed; frozen at `6761f16b12485348bb5364c3000008486120522d`).
- P5.2 DockerExecutor: non-root containers, dropped capabilities, no-new-privileges, read-only root filesystem, bounded CPU/memory/PIDs/tmpfs, network disabled, workspace-only mount, explicit environment forwarding, timeout/cancellation, and reconciled container cleanup. Independently verified at `7d2115d0b12cb02e958dc10bd8c3a99bc369f3f0` (98 passed, 2 skipped, zero failures/warnings; real Docker integration 2 passed; 12 stress iterations with zero orphan containers).

P5.3 specification is committed. P5.3.1 run/result persistence is implemented, independently verified, and frozen at `fbe2f273d7750912390b86d4aa13c3bc96da9a70`:
- Five validated domain records: VerificationRun, ExecutionRecord, TestCaseResult, TestReport, and ArtifactRecord.
- Versioned single-host JSON persistence with atomic writes, path/symlink protections, per-record locks, optimistic concurrency, and cross-record integrity checks.
- Independent acceptance: 141 passed, 2 opt-in Docker tests skipped in the default suite, 0 failed, 0 warnings; warnings-as-errors and preflight/run-tests/postflight passed; Repository integrity probes 27/27 passed. Both real-Docker opt-in integration probes were separately executed and passed.
- This slice establishes persistence only; it does not claim test execution or JUnit parsing.

P5.3.2 is implemented, independently verified, and frozen at `b0a43d474db965a4db177f5ffd9a21cc9f3cd2b1` (196 passed, 2 default-suite Docker opt-in skips, 0 failed, 0 collection warnings; both real-Docker integration tests separately passed):
- P5.3.2: approved-case workload compiler, fixed pytest runner, platform dispatch, secret redaction, controlled Docker HTTP networking, and path/symlink protections.
- P5.3.3 is implemented, independently verified, and frozen at `1616cd107dd53ef6137e62139b1c8259c6fb9ba2` (230 passed, 2 opt-in Docker skips, 0 failures/warnings; 34 P5.3.3 unit tests passed; 24/24 security probes passed, including BOM-less UTF-16/UTF-32 entity rejection before XML parsing; real pytest JUnit integration passed; real Docker integration 2 passed).
- P5.3.4: real RuoYi success, assertion-failure, and transport-error workflows are independently verified and frozen at `d2b5fd7cb8bc794c1abf9a16cc744352fa81df1f` (243 passed, 3 opt-in skips, 0 failed; warnings-as-errors, compileall, real Docker, and both RuoYi paths passed).

P6.1–P6.10 are independently verified and frozen. P6.11 CI quality-gate status CLI adapter is implemented at `98aa6e51b862e998fceadf1d893aa17fe9bfce18`; its prior acceptance was reported as passing, but detailed test totals are not recorded here.

## V1 local project workspace

V1 introduced the local project workspace. The V2.2 onboarding upgrade changes the primary user workflow to Git-based project creation: existing local RuoYi is initialized as a built-in project, while new projects are cloned from a remote Git URL at a user-selected test branch. Project metadata and the selected branch can be edited later.

Install the package, configure trusted project roots, and start the service:

```bash
python -m pip install -e ".[dev]"
export QE_ALLOWED_PROJECT_ROOTS="/absolute/path/to/workspaces"
# Optional: explicitly identify the already-cloned built-in RuoYi project.
export QE_BUILTIN_PROJECT_PATH="/absolute/path/to/workspaces/ruoyi"
qe-platform-web
```

Open http://127.0.0.1:8765. Existing RuoYi can be marked as a built-in project through `QE_BUILTIN_PROJECT_PATH` (or automatically detected as `ruoyi` beneath the first allowed root / an existing RuoYi-Vue registration). New UI registrations use Git Clone and require a selected remote branch. Clones are stored beneath the first configured allowed root in `clones/`. Project records are stored in `.workspace/platform/projects.sqlite3` by default; `QE_PROJECT_DATABASE`, `QE_QUALITY_ASSET_ROOT`, `QE_HOST`, and `QE_PORT` override the defaults. The server binds to localhost by default. Do not expose this initial single-user service to an untrusted network. Discovery is read-only; cloning writes only into the platform-managed clone directory. Git URLs must not embed credentials; configure HTTPS/SSH credentials in the local Git environment.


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

## Next product delivery

The repository currently has no standalone frontend application. The next stage is to establish the web application and deliver real user workflows incrementally, with frontend and backend work in the same independently accepted commit. V1 project workspace and V2 quality asset explorer are implemented as complete frontend-plus-backend slices. Remaining planned vertical slices cover:
- V3 AI risk analysis and human-reviewed proposals.
- V4 test asset management.
- V5 verification execution and results.
- V6 quality governance, history, gates, and findings.
- V7 repair collaboration and regression traceability.
- V8 CI/observability integrations and operational settings.

See the [Integrated Product Delivery Plan](docs/PRODUCT_DELIVERY_PLAN.md) for slice boundaries, acceptance requirements, and the updated delivery rule.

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

## Development and verification

Each functional product slice is verified against its exact commit. The repository's external developer verification workflow is read-only and validates platform development commits; it is not the product execution engine. Product acceptance additionally requires real browser workflows connected to the platform APIs, relevant backend tests, and real integration checks where applicable.

The development verification cadence is layered: run the L1 quick check for each code commit, execute relevant L2 integration profiles at coherent batch boundaries, and reserve L3 independent Claude Code acceptance for complete product slices and high-risk changes. See [Development Verification Strategy](docs/development/VERIFICATION_STRATEGY.md).

See:
- [Platform architecture](docs/architecture/PLATFORM_ARCHITECTURE.md)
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

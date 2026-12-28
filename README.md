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
- Initial delivery: a focused, explainable single-project workflow. A CLI and machine-readable interfaces may precede a full web UI.

## Architecture principles

1. **Facts before inference.** Preserve source-backed quality assets and evidence; distinguish facts, unknowns, and AI hypotheses.
2. **AI is replaceable.** Do not bind core workflows or data models to one model vendor, coding agent, or prompt format.
3. **The platform owns formal verification.** Platform-managed tasks, execution, result validation, and persistence are the authoritative quality record.
4. **Real results only.** Never mark a test passed because an AI agent says so. Parse actual test results and distinguish assertion failures from infrastructure errors.
5. **Traceability by default.** Relate project revisions, assets, test cases, runs, findings, reports, and artifacts.
6. **Human review at meaningful boundaries.** Require review for ambiguous extraction, material risk decisions, and quality policy changes.
7. **Start narrow.** Implement Java Spring Boot first; expand languages and execution backends only after the core workflow is reliable.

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

Planned:
- Provider-neutral AI quality engineering workflows and governed AI review.
- Quality reports, history, gates, and CI integration as product capabilities.

P4, P5.1, P5.2, and P5.3.1–P5.3.3 are frozen. P5.1 LocalProcessExecutor is for trusted commands only; deliberately detached descendants that escape its POSIX process group are outside its cleanup boundary. P5.2 cleanup has a finite daemon-observation window: an exceptionally late Docker create may outlive it, in which case cleanup reports an explicit timeout rather than claiming success. The repository's external developer verification workflow validates this repository and is not the product execution engine. See the [Roadmap](docs/ROADMAP.md), [Platform Architecture](docs/architecture/PLATFORM_ARCHITECTURE.md), [P4 Test Asset Management Specification](docs/development/P4_TEST_ASSET_MANAGEMENT_SPECIFICATION.md), [P5.1 Execution Foundation Specification](docs/development/P5_1_EXECUTION_FOUNDATION_SPECIFICATION.md), and [P5.3 Runtime Verification Specification](docs/development/P5_3_RUNTIME_VERIFICATION_SPECIFICATION.md).

P6.1–P6.7 are independently verified and frozen, including repository-level repair workflow invariant hardening at `da7fca7fe5c0778b1c51a6171abf13ee13869e64`; P6.8 repair operations and quality feedback is independently verified and frozen at `e0e2cef97116919824c90b908f9e39caa4a1f626`; P6.9 revision quality feedback timeline is independently verified and frozen at `dbd48d1211406fd27767c0d8c044775fad2e6117`; P6.10 CI quality gate status contract is independently verified and frozen at `bdb8ac343e822dc5279ee69c823e79caa95eeab8`; P6.11 CI status CLI adapter is in progress.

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

The repository's external developer verification workflow is read-only and validates platform development commits. It is not the product execution engine. The product's internal verification capability will execute tests for connected systems under test and persist structured outcomes and artifacts.

See:
- [Platform architecture](docs/architecture/PLATFORM_ARCHITECTURE.md)
- [Quality execution architecture](docs/architecture/QUALITY_EXECUTION_ARCHITECTURE.md)
- [AI quality engineer design](docs/architecture/AI_QUALITY_ENGINEER.md)
- [API asset specification](docs/architecture/API_ASSET_SPECIFICATION.md)
- [Roadmap](docs/ROADMAP.md)

## Repository principles

- Keep the system under test independent and read-only during discovery.
- Prefer verifiable increments over speculative abstractions.
- Keep formal records structured; reports and logs are evidence artifacts, not the sole source of truth.
- Never describe planned functionality as implemented.
- Keep secrets out of source control and execution artifacts.

## License

MIT. See [LICENSE](LICENSE).

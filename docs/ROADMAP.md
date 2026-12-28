# Product Roadmap

## Direction

Deliver an AI-driven software quality engineering platform in verifiable stages. Quality assets and traceability come first; AI analysis follows reliable context; platform-managed execution and persistence form the verification loop. The longer-term direction is evidence-driven defect diagnosis and repair collaboration, not merely test failure reporting.

The stages describe capability dependencies, not fixed calendar promises. Implementation may overlap only where dependencies are clear.

## P0 — Quality asset discovery

**Status: implemented and verified.**

- Spring MVC API discovery.
- Java DTO/object schema discovery.
- Inherited DTO fields and reusable type references.
- Bean Validation constraints and Jackson serialization/deserialization rules.
- Source Evidence, deterministic scan output, warnings, and explicit unknowns.

## P1 — Asset relationships

**Status: implemented and verified.**

- Request and response schema references.
- API parameter/body binding relationships.
- Reused DTO relationships and nested object references.
- Relationship Evidence and ambiguity diagnostics.

## P2 — Revisioned assets and change impact

**Status: implemented and verified.**

- Project revision identity and immutable discovery snapshots.
- API and schema additions, removals, and modifications.
- Stable asset identity separated from semantic fingerprints.
- Structured field-level changes and before/after Evidence.
- Deterministic impact analysis across before/after relationship graphs.

## P3 — AI quality engineer

**Status: planned; not part of the current implementation baseline.**

- Provider-neutral model interface.
- Quality context assembly with revision and Evidence references.
- Risk analysis and test scenario proposals.
- Structured output schemas, validation, provenance, and human review.
- Safe handling of untrusted source and model output.

**Acceptance:** AI proposals reference actual project assets and Evidence, pass schema validation, and remain proposals until reviewed.

## P4 — Test asset management

**Status: implemented, independently verified, and frozen.**

- TestScenario and TestCase domain models.
- Declarative ordered test steps and deterministic assertion definitions.
- Links to API assets, schemas, risks, requirements, and project revisions.
- Review lifecycle: draft, in_review, approved, retired.
- JSON persistence with format versioning, atomic writes, and optimistic concurrency checks.
- Deterministic API/schema/risk coverage mapping and uncovered-target reporting.
- Independent read-only acceptance at commit `fd2bea29110b039d06694151156e9987955646f1`: 68 tests passed, zero failures, zero warnings.
- Concurrency acceptance: 20-thread contention (20 rounds) and 12-process contention (5 rounds) each produced exactly one successful update and the remaining expected optimistic-concurrency conflicts.

**Acceptance:** PASSED. P4 is frozen; execution lifecycle and outcomes remain P5 responsibilities.

## P5 — Platform-managed verification execution

**Status: P5.1, P5.2, and P5.3.1–P5.3.4 implemented, independently verified, and frozen. Quality governance capabilities are tracked separately under P6.**

- Verification run/task lifecycle and execution plan.
- P5.1: execution domain, lifecycle, Executor contract, and trusted LocalProcessExecutor; bounded streaming stdout/stderr capture, timeout, cancellation, and structured process outcomes.
- P5.2: Docker-isolated execution with non-root identity, dropped capabilities, no-new-privileges, read-only root filesystem, bounded tmpfs/CPU/memory/PIDs, network disabled, workspace-only bind mount, explicit environment forwarding, timeout/cancellation, and reconciled container cleanup. Independently verified at `7d2115d0b12cb02e958dc10bd8c3a99bc369f3f0`: 98 passed, 2 skipped, 0 failed/warnings; real Docker integration 2 passed; 12 timeout/cancellation stress iterations left zero orphan containers.
- P5.3.1: run/execution/case-result/report/artifact domain records and safe, versioned single-host JSON persistence. Independently verified and frozen at `fbe2f273d7750912390b86d4aa13c3bc96da9a70`: 141 passed, 2 opt-in Docker tests skipped in the default suite, 0 failed, 0 warnings; warnings-as-errors and preflight/run-tests/postflight passed; Repository integrity probes 27/27 passed; both real-Docker opt-in integration probes separately passed. This slice does not yet execute HTTP tests or parse JUnit.
- P5.3.2: convert approved P4 cases into a controlled platform-generated HTTP test workload and execute it through an injected P5 Executor. Independently accepted at `b0a43d474db965a4db177f5ffd9a21cc9f3cd2b1`: 196 passed, 2 default-suite Docker opt-in skips, 0 failed, 0 collection warnings; both real-Docker integration tests separately passed. Controlled HTTP service networking uses an opt-in per-execution Docker internal bridge with only platform-configured immutable target container IDs attached; no-network remains the default. End-to-end RuoYi execution remains outstanding.
- P5.3.3: bounded JUnit parsing and result reconciliation are implemented, independently verified, and frozen at `1616cd107dd53ef6137e62139b1c8259c6fb9ba2`. Independent acceptance: 230 passed, 2 opt-in Docker skips, 0 failures, 0 collection warnings; P5.3.3 unit tests 34 passed; security probes 24/24 passed, including proof that BOM-less UTF-16LE/BE and UTF-32 entity payloads are rejected before ElementTree/Expat; real pytest JUnit integration passed; real Docker integration 2 passed.
- P5.3.4 core workflow: real RuoYi HTTP smoke execution through DockerExecutor, actual JUnit parsing, and retrieval of persisted results/artifacts. Core success/failure acceptance passed at `91ecc3f58445479819aa76d498bec04de4ec5560` (238 passed, 3 skipped, 0 failed; real Docker 2 passed; real RuoYi E2E passed). Current increment hardens connection errors, timeout/cancellation, malformed/missing reports, and container/network cleanup failures.
- Full design and security boundaries: [P5.3 Runtime Verification Specification](development/P5_3_RUNTIME_VERIFICATION_SPECIFICATION.md).
- Executor contract; CI-triggered and AI-assisted integrations may be added through adapters.
- Capture stdout/stderr, exit status, timing, environment metadata, and artifacts.
- Parse JUnit XML and other explicitly supported machine-readable formats.
- Persist run, execution, per-case result, report, finding, and artifact records.
- Distinguish `passed`, `failed`, `error`, `skipped`, and `unknown`.
- Capture first-party diagnostic Evidence such as request/response details, failed assertions, exception stack traces, correlated logs, execution revision, and environment metadata.
- Keep diagnostic collection useful without requiring changes to the application source or mandatory runtime agents.

**P5.1 acceptance:** PASSED at `6761f16b12485348bb5364c3000008486120522d` (80/80 tests passed; 0 failures, 0 skips, 0 warnings; preflight/run-tests/postflight passed). The platform dispatches a validated request through LocalProcessExecutor and returns a structured process result, distinguishing exit failure, timeout, cancellation, and launch error. POSIX process-group descendants are cleaned up, but deliberately detached descendants that escape the process group are outside the trusted executor's cleanup boundary. LocalProcessExecutor is not a sandbox.

**P5.2 acceptance:** PASSED at `7d2115d0b12cb02e958dc10bd8c3a99bc369f3f0`. Full suite 98 passed, 2 skipped, 0 failed, 0 warnings; preflight/run-tests/postflight passed; real Docker integration 2 passed without pulling an image; 12 additional timeout/cancellation stress iterations left zero orphan containers. The executor applies non-root, no-network, read-only-root, dropped-capability, no-new-privileges, resource-bound, and workspace-only mount controls. Cleanup is verified for normal exit, non-zero exit, timeout, and cancellation. A daemon creation delayed beyond the finite `cleanup_timeout_seconds` observation window remains a documented boundary: cleanup returns an explicit timeout error rather than claiming success.

**P5.3.1 acceptance:** PASSED at `fbe2f273d7750912390b86d4aa13c3bc96da9a70`. The independent third verification confirmed 141 passed, 2 default-suite opt-in skips, 0 failed, and 0 warnings; warnings-as-errors and all verification scripts passed. Repository integrity probes passed 27/27, including thread/process concurrency, atomic persistence, path/symlink safety, and report/artifact consistency. Both opt-in real-Docker integration probes were separately executed and passed. Verification was on a single-host Linux/WSL2 local filesystem; multi-host/network-filesystem locking is out of scope. P5.3.1 establishes persistence only, not HTTP test execution or JUnit parsing.

**P5 end-to-end acceptance:** a user launches a run in the platform; the platform executes the selected test suite, validates and stores structured results, and makes the report and Evidence retrievable. An AI narrative or imported Markdown file alone cannot satisfy this criterion.

## P6 — Quality governance and integration

**Status: P6.1–P6.10 independently verified and frozen; P6.11 CI quality-gate status CLI adapter in progress.**

- Deterministic quality gates and configurable policies.
- Quality history, trends, and revision comparisons.
- Finding lifecycle and audit trail.
- CI/CD integration and status reporting.
- Optional runtime diagnostic ingestion through a vendor-neutral Evidence adapter, prioritizing OpenTelemetry/OTLP.
- Optional vendor-specific adapters, such as Alibaba Cloud ARMS, when supported by concrete user demand.
- Evidence correlation across API/DTO/source facts, test results, logs, traces, and runtime exceptions.
- Structured repair tasks containing confirmed facts, code/API location clues, root-cause hypotheses with explicit confidence, fix suggestions, and acceptance criteria.
- Preserve finding/run/revision/evidence provenance in immutable repair task drafts; keep confirmed facts distinct from hypotheses.
- Link repair tasks to immutable fix-commit records and persisted platform-managed regression verification records.
- Operate repair tasks through an auditable lifecycle: claim/assignment, progress updates, blocked/resumed states, review submission, change requests, and regression-backed verification.
- Require the regression run and its persisted quality-gate evaluation to match the fix project and fix revision; only a `passed` gate is a successful repair verification, while `failed` and `inconclusive` remain explicit non-success outcomes.
- Keep source findings open until a human explicitly resolves them; regression success never closes a finding automatically.
- Additional languages/frameworks and executor adapters based on demand.

**Acceptance:** quality gates use persisted, validated results and can report a traceable decision for a project revision. A supported failure workflow can produce an evidence-backed, reviewable repair task and associate a fix with regression results.

### P6.1 — Deterministic quality gates

**Status: implemented, independently verified, and frozen at `5a17e4dc9d3e12601aec2ad25f9d7a675c0c0cb1`.**

- Evaluate only persisted VerificationRun, TestCaseResult, TestReport, and ArtifactRecord records.
- Persist an immutable decision linked to project, revision, run, and a versioned policy snapshot.
- Support minimum pass rate and explicit maximum failed/error/skipped case thresholds.
- Return `inconclusive` for incomplete results, missing/inconsistent reports, unknown outcomes, and abnormal run termination; never infer success from process exit status.
- Persist reasons and outcome counts for auditability.

**Acceptance:** a complete validated all-pass run passes; policy violations fail; incomplete or infrastructure-error runs remain inconclusive; repeated evaluation is idempotent for the same run state and policy version.

### P6.2 — Quality history and revision comparison

**Status: implemented, independently verified, and frozen at `f4ff4dfdba0a8b588612d1cf2a434bbf873c30ea`.**

- Query persisted quality-gate evaluations by project and the complete policy snapshot (ID, version, and all thresholds), preventing same-version/different-configuration history from being mixed.
- Return a bounded, newest-first history with run, revision, decision, counts, pass rate, and evaluation provenance.
- Compare the latest evaluated runs for two distinct revisions under the same policy snapshot.
- Report outcome-count deltas, pass-rate delta, decision changes, and per-case regressions/improvements for case IDs shared by both runs.
- Keep this as a read-only derived view; never mutate runs, reports, case results, or gate evaluations.

**Acceptance:** history is project/policy scoped and deterministic; revision comparisons require available gate history for both revisions; case-level changes are calculated only for shared case IDs; missing history and invalid limits fail explicitly.

### P6.3 — Finding lifecycle and audit trail

**Status: implemented, independently verified, and frozen at `f22a73d1808d65537de4990cf38c6953abbf8373`.**

- Create findings linked to an immutable project revision, verification run, optional case result, and same-run evidence artifacts.
- Maintain open, acknowledged, and resolved states with explicit reopen transitions.
- Record every creation, detail update, acknowledgement, resolution, and reopening as an append-only, sequenced event carrying actor, timestamp, note, and a complete finding snapshot.
- Expose a current finding projection and project/status-scoped listing from the event stream.
- Use optimistic version checks to reject stale transitions; never edit or delete historical events.

**Acceptance:** lifecycle transitions are validated; each successful change adds exactly one auditable event; stale writes and invalid transitions are rejected; finding provenance must match its run; historical events remain immutable.

### P6.4 — Evidence-backed repair task drafts

**Status: implemented, independently verified, and frozen at `652c9945eb57b1d2d6aeaeef193d5ab8a3660e80`.**

- Create immutable repair task drafts from a specific finding version.
- Carry forward project, revision, run, optional case, severity, and evidence artifact provenance.
- Separate confirmed facts, code-location clues, root-cause hypotheses, explicit hypothesis confidence, fix suggestions, and acceptance criteria.
- Require at least one confirmed fact and one acceptance criterion; hypotheses require an explicit confidence value.
- Reject stale finding versions and prevent duplicate task IDs from overwriting existing records.
- Keep drafts reviewable and human-owned; task creation does not resolve or otherwise mutate the source finding.

**Acceptance:** task provenance matches the exact source finding version; structured diagnostic categories remain distinct; invalid or stale drafts are rejected; persisted drafts are immutable and project-scoped.

### P6.5 — Fix commit and regression verification traceability

**Status: implemented, independently verified, and frozen at `c11f9b44293b1466cf292a5c10111efba04a5e37`.**

- Link a repair task to a full Git commit object ID, fix revision, actor, and description in an immutable record.
- Preserve the originating task, finding, project, and source revision provenance.
- Associate one or more persisted regression runs and quality-gate evaluations with a specific fix record.
- Require exact project, fix-revision, run, and evaluation identity agreement before recording a regression result.
- Record all three gate decisions; only `passed` counts as successful verification. `failed` and `inconclusive` remain non-success outcomes.
- Keep fix and verification records append-only and immutable.
- Never resolve a finding automatically; a human must explicitly confirm resolution through the existing Finding lifecycle.

**Acceptance:** a repair task can be traced to a fix commit and to persisted regression evidence for that exact fix revision; mismatched provenance is rejected; failed/inconclusive results cannot be mistaken for success; successful verification does not mutate the source finding.

### P6.6 — Auditable repair task workflow

**Status: implemented, independently verified, and frozen at `7a1ffc165141c719f1a4dca83e273152d759f4ae`.**

- Initialize an append-only workflow when an evidence-backed repair task is created.
- Support claim, start, monotonic progress updates, blocked/resumed transitions, review submission, change requests, and verification.
- Preserve actor, timestamp, note, assignee, progress, linked fix, and regression verification in sequenced immutable events.
- Enforce optimistic sequence checks and per-task locking; stale concurrent transitions must conflict.
- Require 100% progress and a task-linked fix commit before review.
- Require a passed persisted regression verification for the reviewed fix before marking work verified.
- Keep task verification separate from Finding resolution; only the existing human FindingService.resolve transition closes the source finding.

**Acceptance:** PASSED. Independent acceptance confirmed 293 passed, 3 opt-in integration skips, 0 failures; warnings-as-errors, compileall, real Docker (2), and real RuoYi (1) passed. P6.6 workflow history is append-only, recoverable, concurrency-safe, and regression-backed; verification never resolves the source finding.

### P6.7 — Repair workflow invariant hardening

**Status: implemented, independently verified, and frozen at `da7fca7fe5c0778b1c51a6171abf13ee13869e64`.**

- Enforce non-empty explanations for blocked and change-requested transitions inside the Repository append boundary, not only in the Service facade.
- Ensure direct persistence callers cannot create audit events that violate workflow-level required-reason rules.
- Preserve the existing append-only event stream, state machine, per-task locking, and actor/assignee boundaries.
- Add negative tests that attempt to append invalid events directly through the Repository, bypassing RepairTaskService.

**Acceptance:** PASSED. Independent acceptance confirmed 294 passed, 3 opt-in integration skips, 0 failures; warnings-as-errors, compileall, real Docker (2), and real RuoYi (1) passed. Repository-level reason checks run inside the per-task lock before persistence; rejected writes leave event history and files unchanged.

### P6.8 — Repair operations and quality feedback

**Status: implemented, independently verified, and frozen at `e0e2cef97116919824c90b908f9e39caa4a1f626`.**

- Provide read-only project-scoped repair workflow summaries by status, assignee, and linked Finding severity.
- Derive elapsed age, verified lead time, active cycle time, blocked duration, and review turnaround from immutable workflow events using an explicit caller-supplied `as_of` timestamp.
- Surface stale/blocked work using a configurable age threshold; do not invent due dates or silently change task state.
- Correlate current workflow verification decisions with persisted regression records and count Finding reopen events as recurrence signals.
- Keep all metrics as reproducible projections over source records; do not mutate tasks, events, Findings, or quality evidence.

**Acceptance:** PASSED. Independent acceptance confirmed 298 passed, 3 opt-in integration skips, 0 failures; warnings-as-errors, compileall, real Docker (2), and real RuoYi (1) passed. Metrics are deterministic, project-scoped, read-only, and independently recomputable from immutable source records.

### P6.9 — Revision quality feedback timeline

**Status: implemented, independently verified, and frozen at `dbd48d1211406fd27767c0d8c044775fad2e6117`.**

- Build a deterministic, read-only timeline using the latest quality-gate evaluation per revision for an exact policy snapshot.
- Join current Finding status/severity and append-only reopen history to each source revision.
- Join evidence-backed repair task workflow states and recorded regression verification decisions to their originating source revisions.
- Validate Finding, task, fix, and verification provenance; reject incomplete event sequences and mismatched records rather than silently dropping them.
- Keep revisions without a quality-gate evaluation out of the quality trend while retaining their underlying records unchanged.

**Acceptance:** each timeline point is project- and policy-scoped, selects one deterministic latest evaluation per revision, reports current Finding/repair feedback with clearly defined historical semantics, and is a read-only projection over persisted records.

**Acceptance:** PASSED. Independent acceptance confirmed 303 passed, 3 opt-in integration skips, 0 failures; warnings-as-errors, compileall, real Docker (2), and real RuoYi (1) passed. Policy/project isolation, current Finding state, repair provenance, source-revision attribution, and read-only determinism were verified.

### P6.10 — CI quality gate status contract

**Status: implemented, independently verified, and frozen at `bdb8ac343e822dc5279ee69c823e79caa95eeab8`.**

- Translate an existing persisted QualityGateEvaluation into a provider-neutral, versioned CI status payload.
- Map passed to success/exit 0, failed to failure/exit 1, and inconclusive to neutral/exit 2; never collapse inconclusive into success or failure.
- Require an exact policy snapshot and validate evaluation provenance against its persisted run, project, and revision.
- Include stable run/evaluation/revision provenance, policy thresholds, outcome counts, pass rate, and decision reasons.
- Keep status generation read-only and deterministic; do not trigger evaluation, network callbacks, deployment actions, or CI-provider-specific side effects.

**Acceptance:** PASSED. Independent acceptance confirmed 309 passed, 3 opt-in integration skips, 0 failures; warnings-as-errors and compileall passed; real Docker (2) and real RuoYi (1) passed. The three decisions map to success/0, failure/1, and neutral/2; policy snapshot/provenance checks, JSON payload isolation, determinism, and read-only behavior were verified.

### P6.11 — CI quality-gate status CLI adapter

**Status: implementation in progress.**

- Provide an installable `qe-quality-gate-status` command that reads an existing persisted run and matching quality-gate evaluation.
- Emit the P6.10 provider-neutral, versioned JSON payload to stdout without changing its schema or decision semantics.
- Propagate quality decisions as process exit codes: passed 0, failed 1, inconclusive 2; use a distinct operational error code for missing or invalid evidence.
- Accept repository root and the complete policy snapshot through explicit command-line options so CI jobs cannot accidentally reuse an evaluation produced under different thresholds.
- Keep the command read-only: do not evaluate runs, write records, call network services, or depend on a CI provider.
- Support compact machine output by default and optional pretty JSON for local diagnosis.

**Acceptance:** an installed CLI can consume persisted evidence end-to-end, emit valid deterministic JSON, preserve all three quality-gate exit codes, distinguish operational errors, honor the exact policy snapshot, and leave every persisted record unchanged.


## Cross-cutting requirements

- Project and revision identity on all relevant records.
- Evidence provenance and schema versioning.
- Separate confirmed facts from diagnostic clues, hypotheses, and recommendations.
- Least-privilege, isolated execution and secret handling.
- Observability, actionable errors, and reproducible tests.
- No AI-generated result may bypass platform validation.
- Prefer open, vendor-neutral integration contracts; avoid mandatory coupling to a single observability vendor.
- Keep the initial product focused; defer complex web UI and distributed execution until required by a working workflow.

## Current implementation baseline

- P0 discovery, P1 relationships, and P2 versioning/diff are implemented and frozen.
- P4 test asset management is implemented, independently verified (68/68 tests), and frozen at `fd2bea29110b039d06694151156e9987955646f1`.
- P5.1 is implemented, independently verified (80/80 tests), and frozen at `6761f16b12485348bb5364c3000008486120522d`. P5.2 Docker isolation is implemented, independently verified, and frozen at `7d2115d0b12cb02e958dc10bd8c3a99bc369f3f0`.
- P5.3.1 persistence is implemented, independently verified, and frozen at `fbe2f273d7750912390b86d4aa13c3bc96da9a70`. P5.3.2 and P5.3.3 are implemented, independently verified, and frozen; P5.3.4 real-RuoYi success, assertion-failure, and transport-error execution is independently verified and frozen at `d2b5fd7cb8bc794c1abf9a16cc744352fa81df1f` (243 passed, 3 opt-in skips, 0 failed; real Docker and RuoYi integration passed). P6.1 deterministic quality gates are independently verified and frozen at `5a17e4dc9d3e12601aec2ad25f9d7a675c0c0cb1` (257 passed, 3 opt-in skips, 0 failed; real Docker and RuoYi gate integration passed).
- P3 AI workflows remain planned. P5 is underway with a single-host local/Docker execution model, not a distributed runtime fleet.
- OpenTelemetry/OTLP ingestion, ARMS integration, automated repair-task generation, and fix-to-regression traceability are future capabilities; they do not expand the current P4 implementation scope.

See [Platform Architecture](architecture/PLATFORM_ARCHITECTURE.md), [Quality Execution Architecture](architecture/QUALITY_EXECUTION_ARCHITECTURE.md), and [AI Quality Engineer](architecture/AI_QUALITY_ENGINEER.md).

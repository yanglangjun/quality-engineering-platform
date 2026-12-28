# Quality Verification Execution Architecture

## Purpose

Define how the platform will create, execute, record, and report verification work for connected systems under test. This is a product capability and is separate from the repository's external developer verification workflow. This document also defines the boundary between first-party execution evidence and optional external runtime diagnostic evidence.

## Product rule

A formal verification run is created and tracked by the platform. The platform schedules execution, collects process and test outputs, parses machine-readable results, validates state transitions, and persists structured outcomes and evidence.

AI agents may help select tests, prepare data, or diagnose failures under controlled permissions. They cannot declare a test passed or replace platform result validation.

The platform should default to non-invasive verification: source discovery and HTTP-level tests must not require modifying the application source or installing a runtime agent. Deeper runtime diagnostics may be enabled as an optional integration.

## External developer verification versus product execution

- **Repository developer verification:** Claude Code `/verify-commit` currently performs read-only checks of this repository outside the product. It validates platform development commits and is not a product feature.
- **Platform verification:** the future platform creates runs for a connected project, executes its approved test suite, and stores the authoritative run/result/evidence records.

Do not implement platform execution as merely importing the external Markdown verification report.

## Logical lifecycle

1. A user selects project revision, test scope, environment, and execution policy.
2. The platform validates the request and creates a VerificationRun.
3. The scheduler creates one or more ExecutionRecord records.
4. An executor runs the approved test command in a bounded environment.
5. The collector captures exit code, timestamps, stdout/stderr, environment metadata, and artifacts.
6. Parsers ingest supported formats such as JUnit XML.
7. The result validator reconciles process status and case results, including incomplete or contradictory reports.
8. The platform persists structured outcomes and report summaries.
9. First-party and optional external diagnostic evidence is correlated with the run and affected quality assets.
10. AI may analyze failures using immutable execution evidence.
11. The platform may create a reviewable QualityFinding and, in a later stage, a RepairTask.
12. Quality gates evaluate persisted results under deterministic policy.

## Initial execution model

The platform-native execution engine is the core. The local process executor is restricted to trusted controlled commands. Project-specific or untrusted workloads use Docker isolation with non-root identity, dropped capabilities, no-new-privileges, read-only root filesystem, bounded CPU/memory/PIDs/tmpfs, and a single configured workspace mount. Network access is disabled by default. When a platform deployment explicitly configures HTTP targets, DockerExecutor creates a per-execution user-defined bridge marked `--internal`, attaches only the approved target containers by immutable container ID and DNS alias, and joins the runner to that network. The runner is not attached to the targets' other networks; no host networking, published ports, or external default route is enabled. With no explicit targets, the container remains on `--network none`. The temporary network is removed after execution; setup/cleanup failures are explicit errors, never a host-execution fallback. TestCase data cannot choose target containers or network aliases. Docker CLI control environment and container environment are separated; request environment values are written to a private mode-0600 temporary env file, never placed in the CLI argument list or host Docker CLI process environment, and removed after the run returns. Execution policy defines timeout, workspace containment, output bounds, and cleanup. Docker daemon access remains a trusted host service and its socket is never mounted into the workload.

CI-triggered runs and external AI-assisted operations are integrations behind explicit adapters. Regardless of trigger, the platform owns the run identity, accepted result format, provenance, and persistence rules.

## Evidence collection and runtime diagnostic integrations

### First-party evidence is the baseline

The platform should collect useful diagnostic evidence from its own verification workflow without requiring application code changes or a mandatory runtime agent. Depending on the test type and available instrumentation, this includes:

- Test case, step, assertion, and expected/actual values.
- HTTP method, URL, sanitized request headers/body, response status/headers/body, and timing.
- Process exit code, stdout/stderr, timestamps, timeout/cancellation state, and execution environment.
- Exception type, message, stack trace, and correlated application logs when available.
- Project revision, build/package identity when known, and test environment metadata.
- Artifact checksums, parser versions, and provenance.

Sensitive values such as credentials, tokens, personal data, and secrets must be redacted or excluded according to explicit policy. Evidence collection must be bounded to avoid unbounded payloads or log retention.

### Optional external diagnostic evidence

Some failures require deeper runtime context than black-box HTTP tests and application logs can provide. The platform may therefore ingest diagnostic evidence from external observability systems through adapters. This is an enhancement, not a prerequisite for using the platform.

Preferred direction:

- Use OpenTelemetry and OTLP as the vendor-neutral integration contract where practical.
- Accept supported traces, span events/status, exception attributes, trace/span identifiers, and correlated log references.
- Allow an OpenTelemetry Collector or compatible endpoint to forward telemetry to the platform's ingestion adapter.
- Preserve source system, service, environment, timestamp, trace/span identifiers, resource attributes, and original provenance.
- Normalize external telemetry into the platform's Evidence model without pretending that telemetry alone proves a root cause.

Alibaba Cloud ARMS may be supported later as an optional vendor-specific source, especially where a customer already uses it. ARMS is a managed observability product with runtime agent/probe deployment and vendor-specific APIs; it is not the platform's open-source core, test executor, or required dependency. Do not make application teams install ARMS solely to use this platform.

Do not build a proprietary APM agent, bytecode instrumentation framework, distributed tracing backend, or full observability product in the initial scope. Prefer integration with existing systems.

### Evidence interpretation rules

Keep these categories distinct:

1. **Confirmed facts:** actual request/response, assertion result, exception stack, log/trace records, timestamps, revision and environment metadata.
2. **Diagnostic clues:** implicated API, DTO, source symbol, changed asset, related span, or suspicious configuration supported by evidence.
3. **Root-cause hypotheses:** reasoned explanations with supporting and contradicting evidence plus confidence; hypotheses are not confirmed facts.
4. **Repair suggestions:** proposed code/configuration changes and acceptance criteria, subject to developer review.

A failure location is not automatically the defect's root cause. An exception stack or trace narrows the search space but does not, by itself, establish causality.

## Logical records

- **VerificationRun:** project/revision, requested scope, initiator, policy, lifecycle status, timestamps, and aggregate result.
- **ExecutionRecord:** executor identity, command/profile, environment, attempt, process status, exit code, timing, and execution metadata.
- **TestCaseResult:** stable test identifier, outcome (`passed`/`failed`/`error`/`skipped`/`unknown`), duration, message, and source execution.
- **TestReport:** structured summary derived from validated execution records, parser/version, totals, and gate evaluation.
- **QualityFinding:** actionable issue/risk linked to assets, test results, and evidence, with severity and lifecycle.
- **ArtifactRecord:** logs, JUnit XML, attachments, and other collected files with media type, checksum, size, and retention metadata.
- **DiagnosticEvidence:** normalized external or first-party runtime evidence with source, timestamps, correlation identifiers, payload reference, and provenance.
- **AIAnalysis:** provider/model, prompt/context version, referenced evidence, structured output, validation status, and review status.
- **RepairTask:** a later-stage structured work item linked to one or more findings, containing confirmed facts, diagnostic clues, root-cause hypotheses, fix suggestions, acceptance criteria, and lifecycle.
- **RegressionVerification:** a later-stage link between a repair/fix commit and the verification run that validates the fix.

These are logical concepts, not a demand to create all database tables before the execution workflow is understood. A single finding may be linked to multiple failed test cases, APIs, schemas, and source locations; do not assume one failed test equals one defect.

## Result semantics

Keep process outcome separate from test-case outcome:
- `passed`: test assertion completed successfully.
- `failed`: test ran and an assertion or expected behavior failed.
- `error`: test or infrastructure could not complete normally.
- `skipped`: test was intentionally not executed.
- `unknown`: result is missing, malformed, or cannot be reconciled.

A zero process exit code alone does not prove every expected test ran. A missing or malformed report must not be silently treated as success. Timeouts, cancellation, runner crashes, and environment failures must be represented distinctly.

## Persistence and evidence

Structured persisted records are the authoritative queryable history. The initial single-host implementation uses versioned JSON files with atomic writes and per-record operating-system locks; a database backend may replace this repository implementation later without changing the logical record model. Large logs, traces, and report files are stored as artifacts or external references and linked through evidence records. Reports are derived views, not the only source of truth. Persist provenance, parser/adapter version, checksums, and links to project revision, test asset, and execution.

External evidence must retain its original source identity and correlation fields. Ingestion must be idempotent where stable source identifiers are available, tolerate delayed/out-of-order telemetry, and avoid treating missing telemetry as proof that an event did not occur.

## Safety requirements

- No privileged containers by default.
- Explicit CPU, memory, process, and wall-clock limits.
- Restrict host mounts and environment variables.
- Never expose platform credentials to arbitrary test processes.
- Define network policy and cleanup of temporary workspaces.
- Treat test output, external telemetry, and AI analysis as untrusted input.
- Redact secrets and sensitive payload fields before persistence or display.
- Make cancellation and timeout behavior testable.

## Initial acceptance

A user can create a verification run in the platform for a pinned project revision; the platform executes the selected suite in a controlled environment; real case-level outcomes are parsed and validated; and the run, report, and supporting artifacts remain queryable after the process exits. This initial acceptance does not require an external APM agent or observability vendor integration.

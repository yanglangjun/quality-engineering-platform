# Quality Verification Execution Architecture

## Purpose

Define how the platform will create, execute, record, and report verification work for connected systems under test. This is a product capability and is separate from the repository's external developer verification workflow.

## Product rule

A formal verification run is created and tracked by the platform. The platform schedules execution, collects process and test outputs, parses machine-readable results, validates state transitions, and persists structured outcomes and evidence.

AI agents may help select tests, prepare data, or diagnose failures under controlled permissions. They cannot declare a test passed or replace platform result validation.

## External developer verification versus product execution

- **Repository developer verification:** Claude Code `/verify-commit` currently performs read-only checks of this repository outside the product. It validates platform development commits and is not a product feature.
- **Platform verification:** the future platform creates runs for a connected project, executes its approved test suite, and stores the authoritative run/result/evidence records.

Do not implement platform execution as merely importing the external Markdown verification report.

## Logical lifecycle

1. A user selects project revision, test scope, environment, and execution policy.
2. The platform validates the request and creates a VerificationRun.
3. The scheduler creates one or more TestExecution records.
4. An executor runs the approved test command in a bounded environment.
5. The collector captures exit code, timestamps, stdout/stderr, environment metadata, and artifacts.
6. Parsers ingest supported formats such as JUnit XML.
7. The result validator reconciles process status and case results, including incomplete or contradictory reports.
8. The platform persists structured outcomes and report summaries.
9. AI may analyze failures using immutable execution evidence.
10. Quality gates evaluate persisted results under deterministic policy.

## Initial execution model

The platform-native execution engine is the core. The first implementation should use a local process executor for trusted controlled commands where safe, then Docker isolation for project-specific/untrusted workloads. Execution policy must define timeouts, resource bounds, working directory, environment allowlist, network access, mounted paths, and secret exposure.

CI-triggered runs and external AI-assisted operations are integrations behind explicit adapters. Regardless of trigger, the platform owns the run identity, accepted result format, provenance, and persistence rules.

## Logical records

- **VerificationRun:** project/revision, requested scope, initiator, policy, lifecycle status, timestamps, and aggregate result.
- **TestExecution:** executor identity, command/profile, environment, attempt, process status, exit code, timing, and execution metadata.
- **TestCaseResult:** stable test identifier, outcome (PASS/FAIL/ERROR/SKIPPED/UNKNOWN), duration, message, and source execution.
- **QualityReport:** structured summary derived from validated execution records, parser/version, totals, and gate evaluation.
- **QualityFinding:** actionable issue/risk linked to assets, test results, and evidence, with severity and lifecycle.
- **ExecutionArtifact:** logs, JUnit XML, attachments, and other collected files with media type, checksum, size, and retention metadata.
- **AIAnalysis:** provider/model, prompt/context version, referenced evidence, structured output, validation status, and review status.

These are logical concepts, not a demand to create all database tables before the execution workflow is understood.

## Result semantics

Keep process outcome separate from test-case outcome:
- PASS: test assertion completed successfully.
- FAIL: test ran and an assertion or expected behavior failed.
- ERROR: test or infrastructure could not complete normally.
- SKIPPED: test was intentionally not executed.
- UNKNOWN: result is missing, malformed, or cannot be reconciled.

A zero process exit code alone does not prove every expected test ran. A missing or malformed report must not be silently treated as success. Timeouts, cancellation, runner crashes, and environment failures must be represented distinctly.

## Persistence and evidence

Structured database records are the authoritative queryable history. Large logs and report files are stored as artifacts and referenced by ExecutionArtifact records. Reports are derived views, not the only source of truth. Persist provenance, parser version, checksums, and links to project revision, test asset, and execution.

## Safety requirements

- No privileged containers by default.
- Explicit CPU, memory, process, and wall-clock limits.
- Restrict host mounts and environment variables.
- Never expose platform credentials to arbitrary test processes.
- Define network policy and cleanup of temporary workspaces.
- Treat test output and AI analysis as untrusted input.
- Make cancellation and timeout behavior testable.

## Initial acceptance

A user can create a verification run in the platform for a pinned project revision; the platform executes the selected suite in a controlled environment; real case-level outcomes are parsed and validated; and the run, report, and supporting artifacts remain queryable after the process exits.

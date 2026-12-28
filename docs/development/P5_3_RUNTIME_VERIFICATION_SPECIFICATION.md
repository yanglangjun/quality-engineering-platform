# P5.3 — Runtime Verification, Reports, and Persistence Specification

**Status:** P5.3.1–P5.3.3 implemented, independently verified, and frozen; P5.3.4 core real-RuoYi success/failure workflow independently verified, exceptional-path hardening in progress  
**P5.3.1 frozen baseline:** `fbe2f273d7750912390b86d4aa13c3bc96da9a70`  
**P5.3.1 acceptance:** 141 passed, 2 default-suite opt-in skips, 0 failed, 0 warnings; both real-Docker opt-in integration probes separately passed  
**Depends on:** frozen P4 test assets, P5.1 Executor contract, and P5.2 DockerExecutor  
**Initial deployment:** single-host workspace and JSON persistence  
**Initial system under test:** Java Spring Boot / RuoYi fixture  
**Out of scope:** distributed scheduling, runtime fleet, web UI, CI orchestration, AI diagnosis/repair, arbitrary user scripts, browser/UI testing, and mandatory application-side agents

## 1. Purpose

P5.3 connects approved P4 test assets to the platform-owned execution engine. A user starts a verification run; the platform resolves approved cases, renders a controlled HTTP test workload, executes it through an injected P5 Executor, parses the real JUnit XML report, and persists the run, process execution, per-case outcomes, report summary, and evidence artifacts.

The platform—not an external CI system, AI agent, or Markdown report—owns execution dispatch, result interpretation, and the formal record.

A process exit code is not a test outcome. Only a validated machine-readable test report can establish per-case `passed`, `failed`, `error`, or `skipped` outcomes. Missing or invalid reports must never be interpreted as success.

## 2. Increment boundaries

P5.3 is delivered in independently verifiable vertical slices:

### P5.3.1 — Run and result persistence foundation
**Status: implemented, independently verified, and frozen.**

- Define immutable, validated domain records for VerificationRun, ExecutionRecord, TestCaseResult, TestReport, and ArtifactRecord.
- Define run lifecycle separately from process ExecutionStatus and test-case outcome.
- Add atomic, schema-versioned JSON repositories with safe identifiers, path containment, per-record OS locks, and optimistic concurrency where records are mutable.
- Preserve links to project, revision, selected TestCase IDs, and P4 asset references.
- Unit tests cover serialization, invalid state transitions, path traversal, corruption, concurrency, and referential consistency.
- Acceptance at `fbe2f273d7750912390b86d4aa13c3bc96da9a70`: 141 passed, 2 opt-in Docker tests skipped in the default suite, 0 failed, 0 warnings; warnings-as-errors passed; preflight, run-tests, and postflight passed; repository integrity probes 27/27 passed; both real-Docker opt-in integration probes separately passed.
- Verified on a single-host Linux/WSL2 local filesystem. Multi-host and network-filesystem locking are explicitly not guaranteed.
- No test execution or JUnit parsing is claimed in this slice.

### P5.3.2 — Controlled HTTP test workload
**Status: implemented, independently verified, and frozen at `b0a43d474db965a4db177f5ffd9a21cc9f3cd2b1`.**
- Convert only approved P4 TestCase records into a platform-generated test manifest/workload.
- Initial executable step kind: `http_request`; unsupported step kinds fail validation before execution.
- Support explicit method, relative or absolute URL subject to configured base URL policy, headers, JSON body, request timeout, and named environment-variable references for secrets.
- Support deterministic assertions over status code, response headers, JSON body paths, and response text.
- No eval, Python expressions, shell interpolation, arbitrary imports, user-provided source files, or dynamic code execution.
- Enforce URL scheme/host policy, request/response size limits, redirect policy, and per-request timeout. Do not allow a test case to override the configured target allowlist.
- Generate stable pytest test identities from run ID and case ID; write JUnit XML to a known run-scoped artifact path.
- Execute the generated workload only through an injected P5 Executor (DockerExecutor for untrusted project/test workloads; LocalProcessExecutor only for trusted platform-controlled commands).
- Current compiler increment deliberately accepts exactly one `http_request` step per case because the P4 assertion model does not yet identify which response a multi-request case should assert against. Multi-step HTTP workflows require an explicit response/step binding model before they are enabled.
- Redirects are not followed in this increment. A 3xx response is returned as an ordinary HTTP response for explicit status/header/body assertions; the runner never follows its Location target. The runner rechecks the normalized manifest host allowlist before issuing each request.
- The platform-generated runner and its dependencies are versioned platform assets, not user-controlled scripts.
- The platform dispatch service creates a run from approved P4 case IDs, writes a platform-owned manifest, and invokes a fixed pytest runner command through an injected Executor. Successful process execution remains `running` until P5.3.3 validates JUnit and reconciles case outcomes; process status alone never establishes test success.
- Persisted ExecutionRecord and ArtifactRecord entries are cross-linked. Secret values are resolved before run creation and redacted from process output, error messages, and bounded JUnit artifacts before persistence.
- Workspace workload paths reject symlinks and path escapes; manifest creation uses exclusive no-follow file creation, JUnit reads use no-follow regular-file access, and report reads are size bounded. Run IDs are bounded to keep derived execution IDs valid before any run record is created.

### P5.3.3 — JUnit parsing and outcome reconciliation
**Status: implemented, independently verified, and frozen at `1616cd107dd53ef6137e62139b1c8259c6fb9ba2`.**

- Independent acceptance: 230 passed, 2 opt-in Docker skips, 0 failures, 0 collection warnings; 34 P5.3.3 unit tests passed; real pytest JUnit integration passed; real Docker integration 2 passed.
- Security acceptance: 24/24 probes passed. UTF-16LE/BE and UTF-32 payloads without BOM, including internal entity declarations, are rejected before ElementTree/Expat is invoked; NUL-byte variants are rejected; UTF-8 JUnit and UTF-8 BOM remain supported.
- Implemented in `verification/junit.py`: bounded JUnit parsing, exact `run_id::case_id` mapping, duplicate/unknown/missing identity diagnostics, bounded failure evidence, artifact hash/size/path checks, per-case result persistence, report count reconciliation, and terminal run-state reconciliation.
- Parse JUnit XML as untrusted input with DTD/external entities disabled; reject entity declarations and enforce byte, element, nesting, attribute, text, and testcase-count limits.
- Support a `testsuites` root and a single `testsuite` root; reject unsupported or malformed structures deterministically.
- Map testcase identities only through an explicit run manifest; do not trust arbitrary classname/name values as database IDs.
- Distinguish passed, failure, error, skipped, and unknown outcomes. Suite-level errors, duplicate/unknown testcase identities, missing expected cases, and malformed XML become diagnostics and cannot produce a false passed outcome.
- Preserve failure/error message and bounded traceback as evidence; do not infer root cause.
- Reconcile process status and report status without conflating them:
  - Valid report with one or more failures => run is `failed` with failed test outcomes, even if process exit code is zero.
  - Valid all-pass report and successful process => completed/pass.
  - Process timeout/cancel => run timed_out/cancelled; parsed partial results may be retained but cannot make the run `completed` successfully.
  - Non-zero process exit with a valid report => retain test outcomes and mark execution diagnostics; run is failed if report has failures, otherwise execution/run is error because the runner did not complete cleanly.
  - Missing, oversized, malformed, or inconsistent report => execution/run error or unknown; never produce a `passed` outcome.
- `skipped` is not `passed`. `unknown` is not silently counted as `passed`.

### P5.3.4 — End-to-end RuoYi runtime verification
**Status: core real-RuoYi success/failure workflow passed at `91ecc3f58445479819aa76d498bec04de4ec5560`; exceptional-path hardening in progress. P5.3.1–P5.3.3 remain frozen.**
- Added `VerificationRunService` as the library entry point to dispatch an approved run, reconcile its JUnit artifact, and retrieve the complete persisted run bundle.
- Added integrity-checked artifact retrieval (regular-file, symlink/path containment, size, and SHA-256 validation).
- Dispatch now leaves every process outcome open for reconciliation. This is required because a non-zero pytest exit can represent real assertion failures, while timeout/cancellation may still produce partial JUnit; only reconciliation owns terminal run-state transitions.
- Added orchestration tests for pass, assertion failure, missing/malformed JUnit, timeout, cancellation, persisted bundle retrieval, and artifact tampering.
- Added an opt-in real-RuoYi Docker integration probe using two approved HTTP cases against the fixture's public `/captchaImage` endpoint: one expects HTTP 200 and passes; the second deliberately expects HTTP 418 and must be recorded as a real assertion failure. The combined run must persist one passed case, one failed case, a failed VerificationRun, the actual JUnit report, and linked execution/artifact records.
- Dispatch stages the platform-owned `http_runner.py` into each run's isolated workspace using exclusive, no-follow file creation. The Docker container therefore executes the runner from its sole mounted workspace and does not depend on or receive a mount of the platform source repository; the repository-path/PYTHONPATH assumption is removed.
- The probe uses DockerExecutor's per-run internal network and attaches only the explicitly supplied RuoYi container ID under the `ruoyi.test` alias. Build the dedicated runner image once with `docker build --pull=false -f Dockerfile.verification-runner -t qe-verification-runner:local .` from `api-discovery`; the base `python:3.11-slim` image must already exist locally. The integration test never pulls images.
- RuoYi source checkout is standardized at `.workspace/ruoyi` across bootstrap, database initialization, application startup, and Docker build scripts.
- Run the real fixture probe with `QE_P534_RUOYI_CONTAINER=qe-ruoyi QE_P534_RUOYI_REVISION=<fixture-commit> QE_P534_RUNNER_IMAGE=qe-verification-runner:local pytest -v tests/integration/test_p5_3_4_ruoyi_runtime_integration.py` from `api-discovery`. Start the database/Redis and RuoYi services first; the container and runner image must already be present.
- Core acceptance passed: full suite 238 passed / 3 opt-in skips / 0 failed; warnings-as-errors, compileall, Dispatch/RunService 22-test specialization, real Docker 2-test integration, and the real RuoYi success/failure probe all passed at `91ecc3f58445479819aa76d498bec04de4ec5560`.
- Exceptional-path hardening adds persisted executor-launch-error coverage, a real RuoYi connection-failure/JUnit-error probe, Docker network cleanup failure reporting, and retry after a partial network-setup cleanup failure. The fixed runner now performs HTTP I/O in pytest fixture setup: transport/setup exceptions become JUnit `<error>`, while assertion mismatches remain call-phase `<failure>`. Timeout/cancellation, missing/malformed JUnit, and container cleanup are covered by the existing service/Docker suites.
- Do not treat test doubles or a generic HTTP fixture as proof of the required real RuoYi runtime acceptance.

## 3. Domain model

### VerificationRun
One user-requested verification of a project revision and a selected immutable set of approved test cases.
- `run_id`, `project_id`, `revision`, `case_ids`, `status`, `created_at`, `started_at`, `finished_at`, optional `execution_id`, `report_id`, and bounded diagnostics.
- Lifecycle: `queued`, `running`, `completed`, `failed`, `timed_out`, `cancelled`, `error`.
- Terminal state is immutable. A run cannot be restarted in place; retries create a new run.

### ExecutionRecord
A persisted snapshot of one invocation of the P5 Executor.
- Store the exact validated command vector (with secret values redacted), executor kind, process status, exit code, timestamps, duration, bounded stdout/stderr, truncation flags, error type/message, and artifact references.
- Do not persist secret values or environment contents. Persist only allowlisted non-secret environment metadata and secret variable names.
- ExecutionStatus remains P5.1's process-level enum and is not reused as the run or test-case status.

### TestCaseResult
One outcome for one selected case in one run.
- Stable `result_id`, `run_id`, `case_id`, outcome (`passed`, `failed`, `error`, `skipped`, `unknown`), duration, bounded message/traceback, and report testcase identity.
- A run may have one result per selected case. Duplicate report identities are diagnostics and cannot overwrite an existing result.

### TestReport
A validated summary of a parsed report.
- `report_id`, `run_id`, source artifact ID, parser/schema version, counts by outcome, suite diagnostics, and parse timestamp.
- Counts must reconcile with persisted TestCaseResult records; no AI-authored summary is authoritative.

### ArtifactRecord
A metadata record for a run-scoped file such as JUnit XML, stdout/stderr, generated manifest, or bounded diagnostic attachment.
- `artifact_id`, `run_id`, optional `execution_id`, kind, safe relative path, media type, byte size, SHA-256, created timestamp.
- Files are written atomically beneath a configured artifact root; reject symlinks/path traversal, enforce per-file and aggregate quotas, and verify size/hash on read.
- Secrets must be redacted before artifact persistence. Raw environment files and secret-bearing request headers/bodies are never stored.

## 4. Persistence and consistency

- Initial repositories are local JSON repositories under a configured workspace root; no database server is required.
- Use one atomic JSON document per record, schema/format versioning, fsync + atomic replace, and per-record OS locks consistent with the P4 repository's proven single-host model.
- Run creation stores the immutable selected case IDs and revision before dispatch.
- Execution and report records are written as distinct records; a partial failure must remain visible as an error/diagnostic, not erase already collected evidence.
- Repository reads validate format version, record identity, enum values, timestamps, and cross-record ownership.
- Do not claim multi-host or network-filesystem locking guarantees. SQLite/PostgreSQL and distributed coordination are deferred.

## 5. Execution and security boundary

- The platform controls the runner command, working directory, Docker image (through the injected DockerExecutor configuration), report path, and resource limits. A TestCase cannot provide an executable, command, image, mount, or arbitrary file path.
- DockerExecutor is the default for project-controlled workloads. It remains no-network by default. The controlled HTTP access path uses a per-execution user-defined bridge network created with Docker's `--internal` flag. The platform supplies a trusted mapping of lowercase DNS host aliases to immutable 64-character target container IDs through `ExecutionRequest.network_targets`; TestCase assets cannot set or override this mapping.
- Before starting the runner, DockerExecutor creates the isolated internal network and attaches only the explicitly configured target service containers with their approved aliases. The runner joins that network; the target containers retain their other pre-existing networks, but the runner is not attached to those networks. The network is not published to host ports, does not use host networking, and has no external default route. With no configured targets, execution continues to use `--network none`.
- Dispatch requires every HTTP host in the workload allowlist to have an explicit platform-configured network target when using Docker. The runner independently enforces the manifest host allowlist. This limits the runner's reachable peers to the attached target containers; it is not a general-purpose egress firewall and must not attach databases, Docker sockets, or unrelated containers as targets.
- After execution, DockerExecutor removes the runner container, disconnects target containers, and removes the temporary network. Setup or cleanup failures produce an explicit execution error; there is no host-execution fallback. The platform must treat target container IDs as trusted deployment configuration, not user-controlled test data.
- LocalProcessExecutor may run only trusted platform-owned runner commands.
- Secrets are supplied by the caller through an explicit secret resolver before dispatch; they are not part of persisted TestCase assets, run records, command arguments, logs, JUnit XML, or artifacts. Resolved values are passed only as executor environment values and redacted from captured output and report artifacts before persistence.
- Apply bounded execution time, output, report size, response size, case count, and artifact storage.
- No fallback from Docker to host execution on Docker failure.

## 6. API and integration shape

P5.3 initially exposes Python library/service interfaces, not a web UI or REST server:
- create a run from project/revision and approved case IDs;
- execute the run through an injected Executor;
- parse and reconcile the report;
- retrieve run, execution, case results, report, and artifacts.

Interfaces must be deterministic and testable. Executor injection keeps the run service independent of Docker CLI details.

## 7. Acceptance criteria

- Existing P4, P5.1, and P5.2 tests remain green.
- P5.3.1 repositories safely persist and reload all domain records, reject corrupted/unsupported records and path escapes, and demonstrate thread/process contention behavior.
- P5.3.2 acceptance: PASSED at `b0a43d474db965a4db177f5ffd9a21cc9f3cd2b1`; 196 passed, 2 default-suite Docker opt-in skips, 0 failed, 0 collection warnings; both real-Docker integration tests separately passed.
- P5.3.3 acceptance: PASSED at `1616cd107dd53ef6137e62139b1c8259c6fb9ba2`; adversarial XML/security probes, full regression, real pytest JUnit integration, and real Docker integration passed.
- P5.3.4 runs a real RuoYi HTTP smoke suite through DockerExecutor, parses its actual JUnit XML, and retrieves persisted results/artifacts. At least one passing and one failing assertion are demonstrated; service connection errors are represented as JUnit errors and persisted as run-level errors.
- A process exit code alone never creates a `TestCaseResult(passed)` outcome.
- AI output, Markdown imports, and external CI reports cannot bypass platform parsing and persistence.

## 8. Explicit non-goals

No distributed scheduler/runtime fleet, remote executor, arbitrary user scripts, shell execution, browser automation, UI testing, self-hosted APM, mandatory OpenTelemetry/ARMS agent, AI-generated root-cause claims, automatic code repair, web UI, CI orchestration, or multi-tenant authorization in this increment.

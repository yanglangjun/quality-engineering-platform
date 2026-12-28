# P5.1 — Verification Execution Foundation Specification

**Status:** Implemented, independently verified, and frozen at `6761f16b12485348bb5364c3000008486120522d` (80 tests passed)  
**Scope:** execution domain, lifecycle, executor contract, trusted local process executor, and deterministic unit tests  
**Out of scope:** Docker isolation, distributed runners/runtime fleet, HTTP test execution, JUnit parsing, persistent run history, AI diagnosis, CI integration

## 1. Purpose

P5.1 establishes the platform-owned execution boundary. It creates a validated execution request, runs an explicitly selected command through a platform executor, and returns a structured process result. Later P5 increments add isolation, test-framework integration, and durable quality records.

The execution engine is distinct from P4 test assets. TestScenario and TestCase remain design-time definitions; execution attempts and outcomes must not be written into those objects.

## 2. Initial domain concepts

- **ExecutionRequest:** caller-supplied execution ID, project/revision context, executor selection, command and arguments, working directory, environment overrides, timeout, and optional metadata.
- **ExecutionResult:** execution ID, terminal status, process exit code when available, start/end timestamps, duration, stdout/stderr, timeout/cancellation indicators, and structured error information.
- **Executor:** protocol that accepts a validated request and returns an ExecutionResult. Implementations must not invent test-case outcomes.
- **ExecutionStatus:** succeeded, failed, timed_out, cancelled, and error are the terminal process outcomes represented by the current enum. queued/running are orchestration lifecycle states reserved for a later scheduler; they are not currently emitted by LocalProcessExecutor. These describe process execution, not test assertion outcomes.

P5.1 does not yet define VerificationRun, TestCaseResult, or QualityReport persistence. Those belong to later P5 increments after the executor contract is exercised.

## 3. Executor contract

The contract must:
- Accept one validated execution request.
- Return one structured result for every accepted execution, including launch failures.
- Preserve stdout and stderr separately.
- Record process exit code only when a process was successfully started and exited.
- Distinguish non-zero exit, timeout, cancellation, and runner/launch errors.
- Use monotonic time for duration and timezone-aware UTC timestamps for event times.
- Avoid shell interpolation by executing an argument vector directly.
- Avoid logging environment variable values or secrets.
- Make timeout and cancellation behavior deterministic and testable.

A non-zero exit code means the command failed; it does not itself mean a test assertion failed. Test outcomes will be parsed from supported test reports in a later stage.

## 4. LocalProcessExecutor trust boundary

LocalProcessExecutor is for explicitly trusted commands in a controlled development environment. It is not a security sandbox and must not be presented as safe for arbitrary untrusted project code. On POSIX it terminates the process group it creates, but a deliberately detached descendant (for example, one that calls setsid() and escapes that process group) is outside this cleanup boundary. Such a workload may outlive the request and keep daemon output-reader threads blocked until the detached process closes its inherited pipes. This is an explicit trusted-command limitation, not a containment guarantee; untrusted workloads require P5.2 Docker isolation.

Initial safeguards:
- Require an existing working directory and a non-empty executable/argument vector.
- Execute without a shell.
- Accept environment overrides as explicit key/value data; do not implicitly copy the full host environment into the child process.
- Apply a finite wall-clock timeout to the complete execution lifecycle, including inherited stdout/stderr pipes; terminate the POSIX process group when descendants keep those pipes open after the direct child exits.
- Capture stdout and stderr without merging them.
- Support cooperative cancellation and terminate/kill escalation for the managed process/process group where the platform permits; descendants that deliberately escape the process group are not contained.
- Do not expose platform credentials by default.
- Bound output capture to a documented maximum using streaming readers; report truncation explicitly rather than silently dropping evidence. Reader threads must be drained or terminated within the execution deadline.
- Never permit the executor to change its working directory outside the caller-selected path.

P5.2 DockerExecutor will be the isolation boundary for project-specific or untrusted workloads. It must default to non-root, non-privileged containers, bounded CPU/memory/process/time, restricted mounts, explicit network policy, and no host Docker socket mount.

## 5. Request validation

Validate identifiers and command structure before launch. Reject empty commands, invalid timeouts, non-string environment keys/values, invalid working directories, and malformed identifiers. Environment keys must not contain equals signs or NUL; values must not contain NUL. Do not serialize environment values into routine diagnostic messages.

The first increment may accept a caller-provided working directory but must document that callers are responsible for selecting a trusted directory. A future project/workspace service will provide stronger project-root containment.

## 6. Testing and acceptance

Unit tests must cover:
- Request validation and serialization where supported.
- Successful command execution and captured stdout/stderr.
- Non-zero exit status.
- Timeout with process termination.
- Cancellation.
- Launch failure and structured error result.
- Output truncation behavior.
- No shell interpretation of metacharacters.
- Environment allowlist behavior.
- Stable result serialization and status semantics.

**Acceptance:** the platform can create a validated execution request, dispatch it through the Executor contract to LocalProcessExecutor, and receive a structured result that accurately represents process lifecycle and output. No AI or imported report can manufacture an execution result.

## 7. Planned follow-on increments

- **P5.2:** DockerExecutor, isolation policy, resource bounds, workspace/mount policy, cleanup, cancellation and artifact collection.
- **P5.3:** connect approved P4 test assets to executable profiles; run real HTTP/API tests against RuoYi; parse JUnit XML and supported result formats; persist VerificationRun, TestExecution, TestCaseResult, QualityReport, and ExecutionArtifact records.
- **Later P5/P6:** first-party request/response and diagnostic evidence, findings, quality gates, history, and optional CI/telemetry integrations.
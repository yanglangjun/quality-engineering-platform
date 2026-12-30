# V3.4 — Regression Plans and Evidence-Backed Execution

## 1. Goal

Connect the V3.3 human-reviewed regression selection to the existing P5 verification foundation. V3.4 must turn a transient selection into a durable, revision-bound regression plan, execute only explicitly approved test cases through a configured executor, reconcile authoritative test outcomes, retain verifiable evidence, and evaluate a quality gate.

This is an integration and completion phase, not a second execution framework. Reuse the existing execution and verification packages.

## 2. Current baseline

The repository already contains these P5 capabilities:

- Executor contract plus local-process and Docker implementations.
- Validated process request/result models with succeeded, failed, timed_out, cancelled, and error process states.
- Project-scoped verification records: VerificationRun, ExecutionRecord, TestCaseResult, TestReport, ArtifactRecord, and QualityGateEvaluation.
- JSON verification repository with atomic record persistence and conflict detection.
- Platform-owned HTTP workload generation and dispatch for approved test cases.
- JUnit parsing and reconciliation. A process exit code is not treated as a test outcome.
- Artifact retrieval with path, file-type, size, and SHA-256 validation.
- Deterministic quality-gate evaluation and quality history.

The current V3.3 regression-selection endpoint is intentionally transient. It returns candidates and coverage gaps but does not persist a plan or invoke an executor. The current web server wires test-asset and regression-selection services, but does not yet expose the P5 verification workflow as a V3.3-connected plan-to-run experience.

## 3. Architecture decisions

1. **Reuse P5.** Keep `api_discovery.execution` and `api_discovery.verification` as the execution/evidence foundation. Do not introduce parallel Run, Execution, Report, Artifact, or QualityGate models.
2. **Add a RegressionPlan aggregate.** A plan records the reviewed Diff, source revisions, direct/indirect impact summary, coverage gaps at plan creation, selected approved case IDs, case-definition fingerprints, actor, timestamps, and plan lifecycle.
3. **Plan and run are different records.** A plan is the approved intent and immutable selection snapshot. A VerificationRun is one concrete attempt to execute that plan. Re-running creates a new run linked to the same plan; it never overwrites prior results.
4. **Bind execution to immutable inputs.** Persist base/head revision SHAs and a canonical SHA-256 fingerprint plus updated_at for each selected TestCase. Before dispatch, re-check project ownership, approved status, updated_at, and fingerprint. If a case changed or is no longer approved, reject execution and require a refreshed plan.
5. **Only approved cases execute.** Draft, in_review, and retired cases may appear in V3.3 recommendations but cannot be included in an executable plan. Plan creation rejects any selected case outside the exact Diff candidate set or any selected case not approved.
6. **Explicit execution.** Creating a plan never starts tests. Starting a run is a separate user action. No implicit auto-run, fallback executor, or hidden retries.
7. **Truthful result semantics.** Process status and test-case outcome remain separate. A zero process exit code alone never means tests passed. Missing, malformed, incomplete, or inconsistent JUnit evidence produces unknown/error outcomes and an inconclusive gate, not success.
8. **No silent executor fallback.** The deployment must explicitly configure an executor kind and its safety policy. Docker HTTP workloads require explicitly configured controlled network targets. If the configured executor is unavailable, record an error; do not fall back to host execution.
9. **Project isolation and auditability.** Every plan, run, case, artifact, report, and gate must be validated against the same project and revision context. Plan and run history is append-oriented; terminal evidence is not silently overwritten.
10. **Human governance remains explicit.** Plan creation records the responsible actor and the selected cases. Quality-gate evaluation is a machine-computed result under a versioned policy, not a replacement for a release owner's decision.
11. **One canonical test-asset storage contract.** All test scenarios and cases use `<QE_TEST_ASSET_ROOT>/<project_id>/{scenarios,cases}/`. Test-asset conversion, lifecycle management, regression selection, and plan validation must share this project-scoped repository layout. The former V3.2 flat layout `<QE_TEST_ASSET_ROOT>/{scenarios,cases}/` is legacy-only: matching records are copied atomically into the project directory after validating the embedded `project_id`; legacy files are retained for recovery, never imported across projects, and never allowed to overwrite conflicting canonical records.

## 4. Domain model

### 4.1 RegressionPlan

Add an immutable or versioned project-scoped record with at least:

- `plan_id`, `project_id`, `diff_id`
- `base_revision`, `head_revision`, `base_snapshot_id`, `head_snapshot_id`
- `selected_case_ids` (unique, ordered deterministically)
- `case_snapshots`: for each selected case, `case_id`, `case_updated_at`, canonical `spec_sha256`
- `changed_assets`, `impacted_assets`, and `coverage_gaps` snapshot from V3.3
- `selection_fingerprint` over the canonical plan inputs
- `status`: `ready`, `stale`, or `retired`
- `created_by`, `created_at`, `updated_at`
- optional `note`

A plan is ready only when it contains at least one unique selected case and every selected case is approved, belongs to the project, and is a candidate for the referenced Diff. A plan with zero selected cases is rejected rather than treated as an empty successful run.

A plan is stale when the Diff/revision context is unavailable or any selected case's approved status, updated_at, or canonical specification fingerprint no longer matches the captured snapshot. Stale plans cannot execute; users must regenerate and reconfirm the selection.

Plan updates should not mutate the selected case set in place. A changed selection creates a new plan, preserving the previous plan as audit history.

### 4.2 VerificationRun linkage

Extend the existing VerificationRun with backward-compatible optional fields:

- `plan_id`
- `diff_id`
- `attempt_number` (per plan, starting at 1)
- `triggered_by`

Keep existing `case_ids` as the exact execution set. The run's `revision` must equal the plan's `head_revision`. Existing P5 runs without `plan_id` remain readable and retain their current behavior.

Each run attempt is unique and immutable in its terminal state. A retry creates a new run ID and attempt number.

### 4.3 Existing evidence records remain authoritative

Continue using the existing records:

- `ExecutionRecord`: process invocation and process status.
- `ArtifactRecord`: content-addressed metadata (kind, size, SHA-256, safe relative path).
- `TestReport`: parser version, reconciled counts, diagnostics.
- `TestCaseResult`: one authoritative parsed outcome per selected case.
- `QualityGateEvaluation`: immutable policy/version and decision.

Do not duplicate their fields into RegressionPlan. Link through plan_id/run_id/artifact IDs.

## 5. Lifecycle and state transitions

### Plan lifecycle

- `ready`: immutable selection snapshot is valid and may be executed.
- `stale`: source Diff or one or more selected case definitions no longer match the snapshot; execution is blocked.
- `retired`: manually retired and no longer executable.

A new selection always creates a new plan. Do not revive a stale or retired plan by mutating its inputs.

### Run lifecycle

Reuse the existing VerificationRun lifecycle:

- `queued` → `running` → terminal: `completed`, `failed`, `timed_out`, `cancelled`, or `error`.

The existing JUnit reconciliation service owns terminal status decisions. The dispatch layer must not close a run based only on process exit status.

### Case outcomes

Reuse existing outcomes: `passed`, `failed`, `error`, `skipped`, `unknown`.

### Quality gate

Reuse existing decisions: `passed`, `failed`, `inconclusive`.

A gate is inconclusive if case results are incomplete, the report is missing/invalid/inconsistent, the run did not complete normally, or any outcome is unknown. A passed gate requires complete reconciled evidence and all versioned policy conditions.

## 6. Proposed API surface

All endpoints are project-scoped and enforce project ownership.

- `POST /api/projects/{project_id}/quality-assets/test-assets/regression-plans`
  - Request: `diff_id`, `selected_case_ids`, optional `note`.
  - Rebuilds V3.3 candidates server-side; never trusts client-provided candidate metadata.
  - Validates every selected ID against that candidate set and approved case status.
  - Returns the persisted plan and captured fingerprints. Does not execute.

- `GET /api/projects/{project_id}/quality-assets/test-assets/regression-plans`
  - Lists plans and their latest run summary.

- `GET /api/projects/{project_id}/quality-assets/test-assets/regression-plans/{plan_id}`
  - Returns plan snapshot, staleness diagnostics, attempts, and evidence links.

- `POST /api/projects/{project_id}/quality-assets/test-assets/regression-plans/{plan_id}/runs`
  - Explicitly starts a new attempt after revalidating plan and case fingerprints.
  - Request includes a configured execution policy/profile identifier; it must not accept arbitrary shell commands, arbitrary working directories, or untrusted executor configuration.
  - Returns a run ID and current status. The HTTP request should not wait indefinitely for long-running tests; dispatch should be bounded and the run state retrievable.

- `GET /api/projects/{project_id}/quality-assets/test-assets/regression-runs/{run_id}`
  - Returns run, process execution, case outcomes, reports, artifacts, and gate evaluation.

- `GET /api/projects/{project_id}/quality-assets/test-assets/regression-runs/{run_id}/artifacts/{artifact_id}`
  - Streams an artifact only after project/run ownership, safe path, size, and SHA-256 checks.

- `POST /api/projects/{project_id}/quality-assets/test-assets/regression-runs/{run_id}/quality-gate`
  - Evaluates or retrieves the deterministic gate under a versioned policy. Repeated evaluation under identical inputs is idempotent.

Existing P5 routes or services should be reused where already exposed; avoid duplicate endpoint semantics.

## 7. Execution adapter strategy

### First supported workload

Start with the existing fixed HTTP workload runner because the current TestStep model and P5 dispatch already support it. The platform compiles approved TestCase definitions into a platform-owned manifest and fixed runner invocation. Test assets never supply arbitrary commands.

### Executor profiles

Use explicit deployment configuration:

- `local_process`: trusted deployment-only commands; not a sandbox and disabled for untrusted project workloads by default.
- `docker`: preferred isolation boundary for project test workloads, with non-root user, read-only root filesystem, dropped capabilities, resource limits, bounded output, no Docker socket mount, controlled network targets, and cleanup verification.

Do not let a project request choose arbitrary Docker images, host mounts, shell commands, or daemon settings. Those are operator-controlled profiles.

### Later adapters

JUnit/pytest and additional adapters should implement a narrow workload/runner contract and produce normalized report artifacts. Each adapter must define supported TestStep kinds, report format/version, cancellation behavior, timeout behavior, and evidence requirements before being enabled.

## 8. UI workflow

1. In the V3.3 regression panel, select only approved cases for plan creation; show non-approved candidates as recommendations but disable them for execution.
2. Click **Create regression plan**. Show the durable plan ID, Diff, base/head revisions, selected cases, and captured case versions.
3. Show a separate **Start execution** action. Require explicit confirmation that tests will run against the configured target/environment.
4. Show run lifecycle separately from per-case outcomes and process status.
5. Display JUnit summary, per-case outcomes, logs, diagnostics, and downloadable evidence artifacts.
6. Display quality-gate decision, policy version, reasons, and missing-evidence warnings.
7. Allow a new attempt without overwriting previous attempts. If a plan is stale, explain which case changed and require a new plan.

## 9. Security, reliability, and audit requirements

- Project isolation for plans, cases, runs, reports, artifacts, and gates.
- Validate selected case IDs, approved status, and candidate membership on the server.
- Capture canonical test-definition fingerprints and revalidate immediately before execution.
- Keep executor configuration operator-owned; never accept raw command execution parameters from the browser.
- Apply bounded timeout, output limits, process/container cleanup, and cancellation.
- Keep secrets out of commands, logs, artifacts, and API responses; resolve secrets only through the configured secret resolver.
- Validate artifact path, symlink status, regular-file type, size, and SHA-256 on every retrieval.
- Make plan creation idempotent for a client-supplied idempotency key or deterministic request fingerprint; do not create duplicate plans on retry.
- Prevent duplicate concurrent attempts for the same plan unless a deliberate parallel-run policy is introduced.
- Persist enough state to recover or mark interrupted runs after process/server restart; never silently convert an orphaned running state to passed.
- Keep append-only audit information for plan creation, run start, cancellation, completion, gate evaluation, and artifact retrieval where the audit subsystem supports it.

## 10. Delivery slices

### V3.4.1 — Durable regression plan

- RegressionPlan model, project-scoped JSON repository, serialization/backward compatibility.
- Create/list/detail APIs.
- Server-side candidate/approval/project/Diff validation.
- Case-definition fingerprints and stale-plan detection.
- UI create/list/detail plan workflow; no test execution from this slice.

### V3.4.2 — Plan-to-run orchestration

- Link VerificationRun to plan and attempt number.
- Revalidate plan and cases before dispatch.
- Explicit start-run API and UI action.
- Integrate existing VerificationRunService and configured P5 executor profile.
- Concurrency guard and interrupted-run handling.

### V3.4.3 — Evidence and result workbench

- Run detail UI for process status, case outcomes, JUnit report, diagnostics, and artifacts.
- Secure artifact retrieval and integrity checks.
- Retry as a new attempt; preserve previous evidence.

### V3.4.4 — Quality gate closure

- UI for versioned policy evaluation and reasons.
- Persist and display passed/failed/inconclusive distinctly.
- Ensure release decisions never infer success from process exit code or incomplete reports.

## 11. Acceptance criteria

1. Creating a plan persists it and does not invoke an executor.
2. Empty selection, duplicate IDs, non-candidate IDs, unapproved cases, and cross-project cases are rejected.
3. Plan records Diff, exact base/head revisions, selected case IDs, and deterministic fingerprints.
4. Changing or retiring a selected case after plan creation makes the plan stale and blocks execution.
5. Starting execution requires an explicit action and creates a new VerificationRun linked to the plan.
6. A second attempt creates a new run and preserves the first run and all its evidence.
7. Process success with failed/missing/malformed JUnit never becomes a passed run or gate.
8. Timeout, cancellation, executor error, test failure, skipped, and unknown outcomes remain distinguishable.
9. Artifacts are project-scoped and fail closed on traversal, symlink, size, or hash violations.
10. Docker execution never silently falls back to host execution and cannot receive arbitrary browser-supplied image/command/mount settings.
11. Concurrent starts cannot create duplicate active attempts for the same plan.
12. Browser workflow is usable end-to-end with no console/page errors and clearly separates plan creation from execution.
13. Existing P5 records without new optional linkage fields remain readable.
14. Standard tests, focused V3.4 tests, browser integration tests, and an isolated end-to-end execution test pass. Real external target execution is opt-in and must use an explicitly isolated test environment.

## 12. Non-goals for V3.4

- Arbitrary shell/script execution authored in the UI.
- General-purpose CI/CD replacement.
- Multi-host distributed worker scheduling.
- Automatic production deployment or release approval.
- Treating AI-generated proposals as approved tests or execution evidence.
- Treating process exit code as a test result.

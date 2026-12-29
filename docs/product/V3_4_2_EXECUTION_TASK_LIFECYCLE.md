# V3.4.2 — Durable Execution Task Lifecycle

## 1. Purpose

Complete the reliability boundary between durable regression plans and the existing P5 verification pipeline. The user-facing start action must return promptly, execution state must survive process restarts as an auditable fact, and an interrupted attempt must never be presented as passed.

This slice is a prerequisite for the V3.5 regression-plan workbench. It is not a new test execution framework.

## 2. Accepted baseline

- V3.4.2 plan linkage and dispatch fingerprint validation are accepted at commit `56000c58f28044f064877a317fe865718a55566a`.
- Independent verification: 407 passed, 0 failed, 3 skipped, 0 warnings; preflight/postflight passed; worktree clean.
- Existing P5 services remain authoritative: `VerificationRunService`, `VerificationDispatchService`, `VerificationResultReconciliationService`, `JsonVerificationRepository`, executor contract and evidence records.
- Known limitations: synchronous plan lock is held throughout execution; an interrupted queued/running Run can remain active after process crash.

## 3. Architecture decisions

1. Introduce a durable `ExecutionTask` aggregate as orchestration state only. It must not duplicate VerificationRun, ExecutionRecord, TestCaseResult, TestReport, ArtifactRecord, or QualityGateEvaluation.
2. Persist the task and its immutable request snapshot before returning HTTP 202. The snapshot includes project_id, plan_id, run_id, attempt_number, diff_id, actor, selected case IDs, plan fingerprint, case fingerprints, and creation time.
3. A task is not a test result. Task states describe orchestration only; Run/process/case outcomes remain sourced from P5.
4. Use a bounded worker model. HTTP handlers enqueue and return; workers claim durable tasks and invoke the existing VerificationRunService. No detached untracked thread per HTTP request.
5. Preserve single-host deployment semantics unless a database-backed distributed coordinator is explicitly introduced. Document filesystem/locking requirements; do not claim multi-host safety or NFS support.
6. Enforce one active task per plan using atomic repository operations and the existing per-plan lock. Lock acquisition must be bounded or non-blocking for request paths; contention returns a conflict/current active task rather than blocking an HTTP thread.
7. Each retry creates a new task and a new P5 VerificationRun attempt. Never reuse a run_id, increment attempt_number durably, and never overwrite previous evidence.
8. Persist the run_id and attempt allocation before dispatch so startup recovery can reconcile a task with a partially created P5 Run.
9. At startup, recover expired worker leases. Tasks that were claimed/running when the process disappeared become `interrupted`; any linked P5 Run still queued/running must be closed through an explicit recovery transition as `error` with diagnostics. Never infer pass, silently re-dispatch, or automatically retry.
10. A retry after interruption is an explicit user action creating a new attempt after plan/case fingerprint revalidation.
11. Cancellation is cooperative and truthful. If the configured executor cannot be safely interrupted, expose cancellation as unsupported or pending; never mark a task cancelled while the process may still be running. Define and test the executor cancellation contract before exposing a cancel action.
12. Keep task state transitions append-auditable with timestamps, actor, worker/lease metadata, and bounded diagnostics. Do not expose secrets, raw environment values, or internal host paths in API responses.

## 4. Task state model

- `queued`: durable task accepted and waiting for a worker.
- `claimed`: worker owns a lease; dispatch has not necessarily started.
- `running`: P5 dispatch/execution is in progress and linked run_id is known.
- `completed`: P5 reconciliation returned a terminal Run; this does not mean tests passed.
- `failed`: orchestration failed before a trustworthy terminal Run could be produced.
- `interrupted`: startup recovery found an expired claimed/running task; linked active Run is reconciled to error where possible.
- `cancel_requested` / `cancelled`: only if a verified cooperative cancellation path exists end-to-end. Otherwise these states are not enabled.

Every transition is validated by the repository with optimistic version/lease checks. Terminal task states are immutable except for a separate administrative recovery event; no direct rewrite of history.

## 5. API contract

All routes are project-scoped and validate project, plan, task, and run ownership.

- `POST /api/projects/{project_id}/quality-assets/test-assets/regression-plans/{plan_id}/runs`
  - Explicitly revalidates plan and persisted case fingerprints.
  - Atomically allocates attempt_number, run_id, and task_id; persists task.
  - Returns HTTP 202 with task summary and status URL. Never waits for executor completion.
  - Duplicate active start returns HTTP 409 with the existing active task reference; it does not block or create another attempt.
- `GET /api/projects/{project_id}/quality-assets/execution-tasks/{task_id}`
  - Returns task state, timestamps, safe diagnostics, linked run_id and current P5 run summary if available.
- `GET /api/projects/{project_id}/quality-assets/test-assets/regression-plans/{plan_id}/runs`
  - Returns task/attempt history and linked Run summaries in stable order.
- Retry is an explicit POST creating a new task after fresh server-side plan/case validation. No implicit retry.

Do not expose cancellation until the executor contract supports safe process/container termination and cleanup.

## 6. Persistence and recovery

- Store task records under a project-scoped task root with atomic write, safe IDs, symlink/path checks, and per-record OS locks.
- Repository operations must atomically claim queued tasks, renew/validate leases, complete tasks, and allocate per-plan attempts.
- Lease expiry is a recovery signal, not proof that a worker is dead. Recovery must run only during single-process startup ownership or under a host-level recovery lock; avoid racing a live worker.
- Recovery must be idempotent. Re-running startup recovery cannot create new attempts or alter already terminal task/run evidence.
- A crash before P5 Run creation yields an interrupted task with no run evidence. A crash after Run creation yields an interrupted task and an error Run if still active. A terminal P5 Run remains authoritative even if task completion persistence was interrupted; recovery should reconcile task status from that terminal Run.
- If storage is corrupt or ambiguous, preserve original records and surface an operator-visible recovery error; do not delete or overwrite evidence.

## 7. UI acceptance scope (handoff to V3.5)

The V3.4.2 lifecycle slice exposes stable APIs; V3.5 must provide:
- durable regression plan list/detail with ready/stale/retired status;
- explicit create-plan and start-execution confirmations;
- immediate task acceptance and polling/refresh without a long-held request;
- task status distinct from P5 Run status and per-case outcomes;
- attempt history, safe diagnostics, and links to reports/artifacts when present;
- clear interrupted/error states and explicit retry action;
- no success badge unless P5 reconciliation and required evidence support it.

## 8. Verification requirements

- Repository tests: schema validation, atomic writes, optimistic conflicts, project isolation, symlink rejection, corrupt-record recovery, legal/illegal transitions.
- Concurrency tests: duplicate start, two workers claiming one task, per-plan attempt allocation, lease renewal/expiry, recovery lock, no duplicate dispatch.
- Crash-point tests: before claim, after claim, after run ID persistence, after P5 Run creation, during executor, after terminal reconciliation but before task completion persistence.
- P5 integration tests: exact run linkage/fingerprints, JUnit reconciliation, artifacts, failed/timed_out/error outcomes, no executor fallback, legacy P5 compatibility.
- HTTP tests: 202 quick return, 409 active task, project isolation, status/history retrieval, retry creates new attempt.
- Browser tests in V3.5: full plan-to-task-to-run journey, refresh/poll behavior, no page/console/failed-request errors.
- Run targeted tests and the complete `scripts/verification/run-tests.sh`, plus preflight/postflight. Report skipped opt-in Docker/RuoYi tests explicitly.
- Claude Code performs read-only independent verification only. It must not modify source files.

## 9. Explicit non-goals

- No new executor, report, result, artifact, or quality-gate framework.
- No multi-host guarantee without distributed coordination.
- No automatic retry or automatic re-execution after crash.
- No arbitrary shell command, image, mount, environment, or executor configuration from browser input.
- No cancellation UI until process/container termination and cleanup are proven.
- No claim that task completion means all test cases passed.

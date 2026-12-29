# V3.4.2 — Durable Execution Task Lifecycle (Architecture Revision 2)

## 1. Purpose and decision

Complete the reliability boundary between durable regression plans and the existing P5 verification pipeline. The start action returns promptly; orchestration state survives process restart; interrupted work is never presented as passed and is never silently re-executed.

**Implementation is not authorized until this revision receives an independent architecture PASS.** This document supersedes the initial lifecycle design.

This remains a single-host, single-service-process feature. It is not a distributed job system and does not introduce a second test execution or evidence model.

## 2. Accepted baseline

- V3.4.2 plan linkage and dispatch fingerprint validation are accepted at `56000c58f28044f064877a317fe865718a55566a`.
- Independent verification: 407 passed, 0 failed, 3 skipped, 0 warnings; preflight/postflight passed; worktree clean.
- P5 remains authoritative: `VerificationRunService`, `VerificationDispatchService`, `VerificationResultReconciliationService`, `JsonVerificationRepository`, executor contract, Run/ExecutionRecord/TestCaseResult/TestReport/ArtifactRecord/QualityGateEvaluation.
- Existing P5 Run state machine permits queued→running and running→terminal (completed/failed/timed_out/cancelled/error). It does not currently permit queued→error. A narrowly scoped explicit recovery transition is therefore required; do not fake queued→running to force a terminal state.

## 3. Supported topology and ownership

### 3.1 Supported deployment

V3.4.2 supports exactly:
- one service process per data directory;
- a fixed-size, bounded worker thread pool inside that process;
- one local host and a local filesystem whose advisory locks and atomic rename semantics have been verified;
- no NFS/network filesystem, no multi-host workers, and no second service process sharing the same data directory.

The process must acquire a non-blocking host owner lock before it opens task workers or performs recovery. If another process owns the lock, startup fails closed with a clear operator error; it must not start HTTP service in a mode that can enqueue/claim/recover tasks. The lock is held for the process lifetime and released by the OS on process exit. A PID is diagnostic only; lock ownership, not PID existence, is authoritative.

This intentionally chooses one process rather than supporting same-host multi-process workers. A future multi-process/multi-host topology requires a transactional database-backed coordinator and is out of scope.

### 3.2 Worker pool and backpressure

- Use a fixed worker count and bounded in-memory wake-up queue. The durable task repository is the source of truth; the in-memory queue is only a wake-up hint.
- At startup, after owner lock and recovery complete, workers scan and claim durable queued tasks. Enqueue wakes workers; missed wake-ups are harmless because workers periodically rescan.
- If durable queued capacity reaches a configured limit, reject new starts with 503/429 and a retry hint; never acknowledge a task that was not durably written.
- Graceful shutdown stops new claims, stops accepting new task starts, and waits a bounded grace period for active workers. If the deadline expires, the process exits without marking a live executor as cancelled; next owner performs crash recovery.

## 4. Immutable task request snapshot

Persist the complete immutable dispatch intent before returning HTTP 202:
- project_id, plan_id, task_id, run_id, attempt_number;
- diff_id, base_revision, **head_revision**;
- selected_case_ids in deterministic order;
- plan fingerprint and per-case fingerprints (updated_at + SHA-256);
- actor/trigger identity, created_at;
- executor profile/kind and execution policy identifier/version selected by trusted server configuration (never arbitrary browser-supplied executable, image, command, mounts, environment, or network policy);
- schema version and idempotency key/request fingerprint when supplied.

The worker MUST dispatch using the snapshot's head_revision, selected_case_ids and fingerprints. It must not re-read a mutable plan to derive the revision or selection. It may re-read current plan/case state only to verify that the frozen plan is still eligible and fingerprints remain current immediately before P5 dispatch. A mismatch fails the task before creating a P5 Run.

Snapshot files are immutable after creation. State/lease transitions are separate versioned metadata or append-only events; they must not rewrite the request snapshot.

## 5. Task aggregate and state semantics

Task stores orchestration metadata and references only. It does not copy P5 test results, reports, artifacts, or quality-gate outcomes.

### 5.1 States in this release

- `queued`: accepted and durably persisted; waiting for worker.
- `claimed`: owned by the process worker; P5 dispatch may not yet have created a Run.
- `running`: linked P5 Run exists and dispatch/execution is underway.
- `completed`: a linked P5 Run has a trustworthy terminal status and reconciliation is complete. This says nothing about test success.
- `failed`: orchestration failed before a trustworthy P5 Run could be created, for example frozen snapshot invalid, pre-dispatch fingerprint revalidation failed, or P5 Run creation failed with no Run persisted. No test result is implied.
- `interrupted`: owner process exited unexpectedly while task was claimed/running; recovery has reconciled or safely quarantined its linked Run/executor.
- `needs_attention`: recovery cannot prove the executor is stopped/cleaned, P5 storage is corrupt/unavailable, or task/Run records conflict. New attempts for the same plan are blocked pending operator resolution.

There are **no cancel_requested or cancelled states and no cancellation endpoint in this release**.

### 5.2 P5-to-task mapping

| P5 state / condition | Task state | Meaning |
|---|---|---|
| P5 Run completed, reconciliation terminal | completed | Run completed; inspect report/case outcomes for pass/fail |
| P5 Run failed | completed | P5 has a trustworthy terminal failed Run |
| P5 Run timed_out | completed | P5 has a trustworthy terminal timeout Run |
| P5 Run cancelled (legacy/external P5 path only) | completed | P5 terminal state; not a task cancellation feature |
| P5 Run error | completed | P5 terminal error Run |
| No P5 Run created; deterministic pre-dispatch/orchestration error | failed | No execution result exists |
| Owner process lost during claimed/running | interrupted | Recovery has safely reconciled the execution |
| Cannot prove process/container termination or data consistency | needs_attention | Retry blocked; operator action required |

A P5 terminal Run is authoritative even if its report is missing or malformed; its report/case outcomes remain inconclusive/error as P5 defines. Task `completed` must never be rendered as “tests passed”. A pass badge is allowed only when P5's reconciled case/report evidence explicitly supports it.

A task may transition to `needs_attention` during recovery if safe reconciliation is impossible. Do not silently convert this to `interrupted` or `failed`.

### 5.3 Retry eligibility

- Explicit retry creates a new task, run_id and attempt_number.
- Retry is allowed from completed/failed/interrupted only if the prior executor is confirmed stopped, the plan/case fingerprints are freshly valid, and no task/Run remains active or quarantined for the plan.
- Retry is blocked for needs_attention.
- Never auto-retry, auto-dispatch, or reuse an allocated attempt/run_id.

## 6. Lease, fencing and task ownership

### 6.1 Lease fields

Each claimed task records:
- worker_id (unique process-instance + worker identifier);
- lease_epoch (monotonically increasing fencing token);
- claimed_at, renewed_at, expires_at (UTC);
- task_version (monotonically increasing optimistic version).

Use a configured lease TTL (initial default 60 seconds) and renew at no more than one-third of TTL (initial default 15 seconds). A dedicated heartbeat thread renews the lease while the worker is blocked inside synchronous `VerificationRunService.execute`; renewal does not depend on execute returning. If heartbeat fails, worker must not write task state after losing ownership; it records diagnostics where possible and lets owner recovery reconcile. It must not start another dispatch.

### 6.2 Fencing

Every claim increments lease_epoch. Every worker-owned mutation (running transition, diagnostics, terminal transition, heartbeat) must atomically check worker_id + lease_epoch + expected task_version. A stale worker's delayed write is rejected. A lease expiration alone never authorizes another worker to claim the same task because only one owner process and its fixed pool exist; it is a recovery signal used after exclusive process ownership is re-established.

If a heartbeat thread cannot prove lease renewal, the process must stop claiming new tasks and enter a fatal/needs-operator state. It must not continue accepting work under uncertain ownership. The running executor may still be alive; recovery must not be attempted until the process owner lock is released.

## 7. Atomic enqueue, active-task exclusion and attempts

### 7.1 Lock scope and order

The per-plan lock covers only the short enqueue transaction: revalidate plan/cases; check active/quarantined task; allocate identifiers and attempt; persist immutable snapshot and task state; persist plan-to-task/run binding or equivalent durable index. It is released before any worker executes P5.

Use a non-blocking or bounded lock acquisition for HTTP requests. Do not use the existing blocking `execution_lock()` across execution in the new task path. Preserve the legacy synchronous service separately until migration is complete; do not change its semantics accidentally.

Lock order is fixed: host owner lock (process lifetime) → per-plan enqueue lock → task repository record/index lock. Worker claim uses the process owner lock implicitly and a task-record atomic claim; it must not acquire the per-plan lock while holding a task-record lock. This avoids lock-order cycles.

Within the per-plan critical section, active-task detection, attempt allocation, and durable enqueue are one atomic logical transaction. If contention or an active task exists, return 409 with active_task_id, state, and status URL when safe. No HTTP thread waits for execution.

### 7.2 Attempt number compatibility

The next attempt number is:
`1 + max(all attempt_number values in durable ExecutionTask records AND all existing P5 VerificationRuns for the same project_id + plan_id)`.

This explicitly includes pre-ExecutionTask P5 Runs created by the accepted V3.4.2 baseline. Persist the allocation before returning 202. An allocated attempt is never reused, even if the process crashes before a P5 Run is created. Gaps are valid and auditable.

If task storage or P5 run history cannot be read completely, fail closed; do not guess an attempt number. Existing legacy P5 Runs without plan linkage do not participate.

### 7.3 Duplicate POST and idempotency

Support optional `Idempotency-Key` scoped to project + plan + actor. Repeating the same key and same request fingerprint returns the original task (202/200 documented response) even after completion; same key with a different request fingerprint returns 409. Without a key, a new POST after the previous task is terminal is a new explicit attempt. Document that clients must retain the key across network retries.

## 8. P5 recovery transition and executor cleanup

### 8.1 Explicit P5 repository contract

Add a narrowly scoped P5 repository/service method, e.g. `recover_active_run(run_id, actor, reason, expected_updated_at)`, with these guarantees:
- only queued or running Run may be recovered;
- target status is error; queued→error is an explicit recovery-only transition, not a fabricated running transition;
- requires non-empty bounded reason, actor, and expected_updated_at optimistic concurrency check;
- writes diagnostics, finished_at, updated_at and an auditable recovery event;
- preserves project_id, plan_id, diff_id, attempt_number, triggered_by, revision and all immutable linkage;
- terminal Runs are immutable; repeated call on the same already-error Run is idempotent only when the recovery event/run state proves it is the same recovery operation; other terminal states are returned unchanged;
- legacy Runs without plan linkage remain readable and unaffected.

If P5 storage is corrupt or unwritable, do not rewrite task/run records; set recovery operator error if possible and surface a startup-blocking diagnostic.

### 8.2 Executor orphan cleanup

Closing a Run is not process termination. Before recovery closes an active Run or allows retry, it must inspect and clean up the executor associated with that run_id.

- LocalProcessExecutor must persist a run-bound process identity (process group/session and start identity to protect against PID reuse) before/at launch; recovery sends bounded termination, escalates if supported, and verifies the process group is gone.
- DockerExecutor must label/name containers with a deterministic run_id association; recovery locates only containers carrying the exact platform ownership labels, stops/removes them with bounded timeouts, and verifies they are stopped/removed. Never target containers by broad image/name matching.
- If current executor implementations cannot reliably identify and verify orphan cleanup after host process death, the task becomes `needs_attention`, the plan is quarantined from new attempts, and operator instructions are surfaced. Do not claim cleanup or allow retry.
- Executor profile/policy must be frozen in the task snapshot. Recovery uses trusted server-side executor adapters, never task/browser-provided commands.
- Do not add arbitrary shell execution as a cleanup shortcut.

### 8.3 Recovery order and idempotent algorithm

Startup sequence:
1. Acquire exclusive host owner lock. If unavailable, fail startup; do not recover.
2. Load task index and P5 Run repository read-only; validate schemas, paths, symlinks and ownership. Corrupt/ambiguous records block automatic recovery and produce operator-visible errors.
3. Scan queued tasks: leave them queued; workers will claim them after recovery. A queued task with a pre-existing linked P5 Run is an interrupted enqueue/dispatch boundary and must be reconciled by run_id, not dispatched again.
4. For each claimed/running task from the prior process owner:
   a. Read linked Run by frozen run_id.
   b. If Run is terminal, reconcile task to completed from the terminal Run without modifying P5 evidence.
   c. If Run is queued/running or absent, inspect executor run binding. If a process/container is found, stop and verify cleanup. If cleanup cannot be proven, mark needs_attention and quarantine plan.
   d. If Run is queued/running and executor is confirmed absent/stopped, call explicit P5 recovery transition to error with expected_updated_at; queued→error is permitted only through this method.
   e. If Run is absent and executor is confirmed absent, mark task interrupted with no P5 result.
   f. Persist task recovery transition using expected version and recovery event ID.
5. If recovery crashes after P5 Run is closed but before Task update, next startup sees the same terminal Run and reconciles Task to completed/interrupted as appropriate without rewriting Run.
6. If Task update succeeds but Run recovery did not, recovery must not treat task as safe; detect mismatch and continue the same deterministic recovery operation. Task state alone never authorizes retry.
7. Only after recovery completes without unresolved ownership ambiguity start workers and accept new enqueue requests.

No lease expiry sweep may independently steal or redispatch a task while the owner process remains alive. The exclusive host owner lock is the recovery authority. UTC timestamps are for audit/diagnostics; OS lock ownership is the liveness authority, avoiding clock rollback as a takeover signal.

### 8.4 Graceful shutdown

Stop accepting new task starts, stop workers from claiming queued tasks, and wait a bounded configured grace period. Workers that finish persist P5 terminal + task terminal. Workers still executing at deadline are not marked cancelled; process exits and the next owner performs the same orphan cleanup/recovery algorithm. Never release host owner lock while worker threads or child executors are still running; if forced termination is unavoidable, process exit releases the OS lock and startup recovery must quarantine any executor whose termination cannot be verified.

## 9. HTTP API contract

Use one consistent namespace:
- `POST /api/projects/{project_id}/quality-assets/execution-tasks` with plan_id and optional Idempotency-Key.
- `GET /api/projects/{project_id}/quality-assets/execution-tasks/{task_id}`.
- `GET /api/projects/{project_id}/quality-assets/execution-tasks?plan_id=...` for plan history, stable order by attempt_number ascending then created_at; bounded page size and cursor/offset.
- `POST /api/projects/{project_id}/quality-assets/execution-tasks/{task_id}/retry` for explicit retry.

Responses:
- 202: snapshot/task durably persisted; include task summary, task status URL in `Location`, and initial state.
- 409: active task, stale/retired plan, fingerprint conflict, idempotency-key mismatch, quarantined plan; return structured reason and active_task summary where authorized.
- 400: malformed request/invalid identifier format.
- 404: unknown or cross-project project/plan/task/run; do not reveal cross-project existence.
- 429/503: bounded queue full or service stopping/not accepting tasks; no task is accepted.
- 500/503: storage/recovery integrity failure; return safe correlation ID, never internal paths/secrets.

The 202 guarantee is made only after snapshot, task, attempt allocation, and lookup/index binding are durably committed (atomic file replacement + required fsync semantics). If the HTTP response is lost after commit, client repeats the same Idempotency-Key to retrieve the original task. API Run summaries must be sanitized; no host paths, secret values, raw environment, or unsafe diagnostics.

## 10. Storage and audit

- Project-scoped task root; strict task/run ID validation; reject symlinked directories/files and path traversal.
- Atomic durable writes, fsync file and containing directory where supported, safe replace, per-record version checks, and append-auditable transition/recovery events.
- Immutable request snapshot separated from mutable state/event journal.
- Preserve corrupt records; never delete or overwrite evidence to make recovery pass.
- Task events include actor, timestamp, prior/new state, reason code, worker_id/lease_epoch where relevant, recovery event ID and safe bounded diagnostics.
- Do not include secrets, raw environment values, full internal host paths or unbounded process output in task records/API.

## 11. V3.5 UI handoff

The UI must:
- show durable plans and ready/stale/retired state;
- explicitly confirm plan and selected cases before starting;
- display immediate task acceptance, polling/refresh, and task status separately from P5 Run status and case outcomes;
- show attempt history, safe diagnostics, P5 report/artifact links and clear needs_attention/quarantine guidance;
- offer retry only when server says retry is eligible;
- never expose cancel controls/status in this release;
- show “tests passed” only when P5 evidence supports it, never from task completed.

## 12. Verification requirements

- **Topology/owner:** second service process sharing data dir fails startup; lock release after process death; no workers/HTTP task acceptance before owner lock and recovery.
- **Claim/lease/fencing:** two workers race one queued task, only one claims; heartbeat renews during blocked execute; stale epoch/version writes rejected; no lease-expiry takeover while owner process lives.
- **Recovery ownership:** startup recovery only after exclusive owner lock; queued tasks are subsequently claimed; second process cannot recover a live first process.
- **Crash matrix:** before enqueue commit; after commit before HTTP response; after claim; after run_id binding; after P5 queued Run creation; after Run becomes running; during LocalProcess/Docker execution; after P5 terminal reconciliation before task terminal write; recovery crash after P5 recovery before Task write.
- **P5 recovery:** queued→error only via recovery API; running→error; expected_updated_at conflict; linkage preserved; terminal immutability; idempotent recovery event; legacy Run compatibility.
- **Orphan cleanup:** LocalProcess process-group identity and PID reuse; Docker exact ownership labels; cleanup timeout/failure produces needs_attention and blocks retry; no unrelated process/container touched.
- **Attempts:** baseline P5 plan-linked attempts 1..N → next task N+1; crash after allocation but before P5 Run leaves a gap and next attempt N+2; concurrent enqueue creates one active task; never reuse run_id.
- **HTTP/idempotency:** 202 quick return with blocked executor and durable Location; duplicate active start 409 with active task; repeated idempotency key returns same task after completion; key mismatch 409; status/history pagination/order; 400/404/409/429/503 matrix; project isolation.
- **Semantics:** all P5 terminal states map to task completed; pre-Run failures map failed; interrupted and needs_attention cases; task completed never implies tests passed; no cancellation enum/route.
- **Storage/security:** atomic writes/fsync, corrupt record preservation, symlink/path traversal rejection, version conflicts, diagnostics redaction, graceful shutdown.
- P5 integration: exact frozen revision/case/fingerprint linkage, JUnit reconciliation, artifacts, no executor fallback, legacy P5 compatibility.
- Run targeted tests and complete `scripts/verification/run-tests.sh`, preflight and postflight; report opt-in Docker/RuoYi skips explicitly.
- Claude Code is read-only independent verifier only; it must not modify source files.

## 13. Explicit non-goals and constraints

- No new executor, report, result, artifact, or quality-gate framework.
- No multi-process/multi-host/NFS guarantee; one service process per local data directory only.
- No automatic retry or re-execution after crash.
- No cancellation states, endpoint, or UI in this release.
- No arbitrary shell command, image, mount, environment, or executor configuration from browser input.
- No claim that task completion means all test cases passed.
- If executor orphan cleanup cannot be proven, quarantine and require operator resolution; do not allow a new attempt.

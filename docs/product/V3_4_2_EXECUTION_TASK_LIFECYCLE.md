# V3.4.2 — Durable Execution Task Lifecycle (Architecture Revision 3)

## 1. Purpose and decision

Complete the reliability boundary between durable regression plans and the existing P5 verification pipeline. The start action returns promptly; orchestration state survives process restart; interrupted work is never presented as passed and is never silently re-executed.

**Architecture gate: PASS WITH RISKS (third independent review).** Implementation is authorized subject to the implementation gates and tests below. This revision incorporates the third-round review.

This remains a single-host, single-service-process feature. It is not a distributed job system and does not introduce a second test execution or evidence model.

## 1.1 Third-review implementation decisions

The following review risks are resolved as explicit implementation constraints:

- **Local operator authorization:** this release is single-user/local. Operator-only quarantine resolution is not exposed as an unauthenticated HTTP capability. The initial implementation accepts a server-configured high-entropy operator token from `QE_OPERATOR_TOKEN`, compares it in constant time, and requires the service to bind to loopback unless an explicit trusted deployment proxy is configured. The token is never returned, logged, or stored in task records. Missing token means operator resolution is disabled (403); ordinary task status/history remains readable. CLI-only resolution may be added later without weakening the service boundary.
- **Operator-resolution crash protocol:** write a durable `operator_resolution_intent` event first; atomically commit task state + quarantine release + matching `operator_resolution_committed` event envelope; on startup, a prepared intent without commit never releases quarantine and is revalidated/replayed only with the same operator_resolution_id and matching task version. A committed event with stale task state is reconciled idempotently; any mismatch remains quarantined.
- **Idempotency namespaces:** keys are scoped by `project_id + plan_id + actor + operation` where operation is `start`, `retry`, or `revalidate`; request fingerprint mismatch within that namespace returns 409. Keys may be reused across distinct operation namespaces without collision.
- **Prepared P5 recovery event + natural terminal Run without marker:** fail closed to needs_attention/quarantine; never invent a marker/event and never map that Run to completed while a recovery intent is unresolved.
- **202 contract:** acceptance is returned only after authoritative task-state record (including idempotency mapping) is durable. Derived indexes are rebuildable and are not part of the commit prerequisite.
- **Post-Run worker exception:** use cleanup + recovery protocol; active Run or unverified executor can never be reduced to task failed.
- **Attempt accounting after operator release:** every committed task attempt remains in the max-attempt baseline even after interrupted/failed resolution; subsequent retry allocates a strictly larger attempt.

These constraints are implementation requirements, not evidence that code currently supports them.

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
| Natural P5 Run completed/failed/timed_out/cancelled/error with no lifecycle recovery marker | completed | Natural P5 terminal state; inspect P5 evidence |
| P5 Run closed by this lifecycle recovery operation with matching recovery_event_id | interrupted | Execution interrupted by owner loss/recovery, despite P5 error status |
| No P5 Run created; deterministic pre-dispatch/orchestration error | failed | No execution result exists |
| Owner lost before Run exists and executor is verified absent | interrupted | No P5 result; recovery complete |
| Cannot prove process/container termination, event identity, or data consistency | needs_attention | Retry blocked; operator action required |

A P5 terminal Run is authoritative even if its report is missing or malformed; its report/case outcomes remain inconclusive/error as P5 defines. Exception: a Run carrying this lifecycle's durable recovery marker maps to task interrupted, not completed. Verify the marker through §8.1; never infer it from error status or diagnostic text alone. Task completed must never be rendered as tests passed. A pass badge is allowed only when P5's reconciled case/report evidence explicitly supports it.

A task may transition to needs_attention during recovery if safe reconciliation is impossible. Do not silently convert this to interrupted or failed. Only the operator-only revalidation flow in §8.4 may release quarantine.

### 5.3 Retry eligibility

- Explicit retry creates a new task, run_id and attempt_number.
- Retry is allowed from completed/failed/interrupted only if the prior executor is confirmed stopped, the plan/case fingerprints are freshly valid, and no task/Run remains active or quarantined for the plan.
- Retry is blocked for needs_attention and any plan-level quarantine, regardless of task state.
- Retry requires an Idempotency-Key scoped to project + plan + actor; same key/fingerprint returns the same retry task, a different fingerprint returns 409. A new key is a new explicit attempt only after eligibility is revalidated.
- Server computes retry_eligible and reason codes; task state alone never authorizes retry.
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

Use a non-blocking or bounded lock acquisition for HTTP requests. Do not use the existing blocking `execution_lock()` across execution in the new task path. Once durable lifecycle is enabled, disable the legacy synchronous RegressionPlanExecutionService.start() and every HTTP/internal direct caller, or route all callers through this same durable enqueue service. Historical P5 Runs remain readable and count toward attempt numbering; no parallel synchronous path may create new Runs.

Lock order is fixed: host owner lock (process lifetime) → per-plan enqueue lock → task repository record/index lock. Worker claim uses the process owner lock implicitly and a task-record atomic claim; it must not acquire the per-plan lock while holding a task-record lock. This avoids lock-order cycles.

Within the per-plan critical section, active-task detection, attempt allocation, and durable enqueue form one logical transaction with a single durable commit point. The authoritative record is the atomically replaced task-state record; indexes and lookup maps are derived/rebuildable, never independent authorities.

Commit protocol:
1. Allocate candidate task_id/run_id/attempt under the per-plan lock. The attempt is not consumed yet.
2. Write immutable snapshot to a unique temporary file, fsync it, atomically rename to its final immutable path, then fsync the containing directory where supported.
3. Atomically write/replace the authoritative task record with status=queued, snapshot_digest, run_id, attempt_number, idempotency key and request fingerprint. This task-record replacement plus required durability flush is the single enqueue commit point. Idempotency mapping is included in this authoritative record/atomic envelope.
4. Rebuild/update plan and idempotency indexes from committed task records. Indexes are caches only; missing/stale indexes are rebuilt before conflict-sensitive writes. Plan→task/run binding is derived from the task record.
5. Return 202 only after step 3 succeeds. If index maintenance fails after step 3, task and attempt remain committed; resolve by idempotency key and rebuild indexes.

Crash semantics:
- Before step 3: no committed task exists; orphan snapshot is unreferenced, consumes no attempt and does not block the plan. After a grace period and reference scan it may be moved to an orphan area or deleted.
- After step 3 but before/during step 4 or before HTTP response: task/attempt are committed; startup rebuilds indexes; same idempotency key resolves to the task; attempt is never reused.
- Index entries referencing missing tasks are discarded/rebuilt. Corrupt authoritative task records fail closed.
- Repository implementation must document platform-specific fsync/rename guarantees; unsupported durability semantics are a deployment blocker.

If contention or an active task exists, return 409 with active_task_id, state, and status URL when safe. No HTTP thread waits for execution.

### 7.2 Attempt number compatibility

The next attempt number is:
`1 + max(all attempt_number values in durable ExecutionTask records AND all existing P5 VerificationRuns for the same project_id + plan_id)`.

This explicitly includes pre-ExecutionTask P5 Runs created by the accepted V3.4.2 baseline. Persist the allocation before returning 202. An allocated attempt is never reused, even if the process crashes before a P5 Run is created. Gaps are valid and auditable.

If task storage or P5 run history cannot be read completely, fail closed; do not guess an attempt number. Existing legacy P5 Runs without plan linkage do not participate.

### 7.3 Duplicate POST and idempotency

Support optional `Idempotency-Key` scoped to project + plan + actor. Repeating the same key and same request fingerprint returns the original task (202/200 documented response) even after completion; same key with a different request fingerprint returns 409. Without a key, a new POST after the previous task is terminal is a new explicit attempt. Document that clients must retain the key across network retries.

## 8. P5 recovery transition and executor cleanup

### 8.1 Explicit P5 repository contract

Add a narrowly scoped P5 method recover_active_run(run_id, actor, reason, expected_updated_at, recovery_event_id):
- Only queued/running Runs may be recovered; target status is error; queued→error is recovery-only, never fake running.
- Require bounded non-empty reason, actor, recovery_event_id and optimistic expected_updated_at.
- Event schema: event_id, run_id, task_id, recovery_operation_id, actor, reason_code/reason, prior_status, new_status=error, expected_updated_at, resulting_updated_at, created_at, schema_version.
- Generate/persist recovery_event_id and recovery_operation_id in a durable Task recovery-intent event before P5 closure. Idempotency key is (run_id, recovery_event_id).
- P5 stores a compact recovery marker (recovery_event_id + recovery_operation_id) atomically with Run status=error. A dedicated P5 recovery-event collection/file namespace stores the full event.
- Two-record protocol: write event prepared; atomically update Run with marker/status; mark event committed. On restart, prepared + matching Run marker is finalized idempotently. Prepared without marker may be retried only while Run remains active and expected_updated_at matches. Marker without event is an integrity conflict → needs_attention; never invent the event.
- Preserve all immutable Run linkage. Terminal Runs are immutable; same event ID + matching marker/event is idempotent; other terminal states remain unchanged.
- queued→error may have started_at/execution_id null because execution never started; explicitly permit null only for this recovery-only path without weakening normal validation.
- Legacy Runs without plan linkage remain readable and unaffected.

If P5 storage is corrupt/unwritable, retain Task recovery intent, quarantine the plan and surface an operator diagnostic.

### 8.2 Executor orphan cleanup

Closing a Run is not process termination. Before recovery closes an active Run or allows retry, it must inspect and clean up the executor associated with that run_id.

- LocalProcessExecutor must persist a run-bound process identity (process group/session and start identity to protect against PID reuse) before/at launch; recovery sends bounded termination, escalates if supported, and verifies the process group is gone.
- DockerExecutor must label/name containers with a deterministic run_id association; recovery locates only containers carrying the exact platform ownership labels, stops/removes them with bounded timeouts, and verifies they are stopped/removed. Never target containers by broad image/name matching.
- If current executor implementations cannot reliably identify and verify orphan cleanup after host process death, the task becomes `needs_attention`, the plan is quarantined from new attempts, and operator instructions are surfaced. Do not claim cleanup or allow retry.
- Executor profile/policy must be frozen in the task snapshot. Recovery uses trusted server-side executor adapters, never task/browser-provided commands.
- Do not add arbitrary shell execution as a cleanup shortcut.

### 8.3 Recovery scan, decision matrix and idempotent algorithm

Scan all tasks, not only prior-owner claimed/running tasks:
- every non-terminal task: queued, claimed, running;
- interrupted tasks whose linked Run is non-terminal or executor cleanup is not durably verified;
- every needs_attention task for read-only revalidation/status refresh;
- any task with prepared/committed recovery intent/event or unresolved executor binding;
- committed tasks with missing/stale derived indexes (rebuild from authoritative records).

A terminal interrupted task with verified executor absence and consistent Run/recovery event is left unchanged. needs_attention is never automatically released; startup may append a read-only observation, but only §8.4 operator action clears quarantine.

Definitions: Run = absent / queued / running / natural-terminal / recovery-closed-terminal. Executor = present / absent-and-verified / unverifiable. Natural-terminal has no lifecycle recovery marker. Recovery-closed-terminal has matching recovery_event_id and recovery_operation_id.

| Task state | Run state | Executor present | Executor absent and verified | Executor unverifiable |
|---|---|---|---|---|
| queued | absent | stop/verify; if safely stopped, interrupted; else needs_attention | leave queued only if no dispatch intent/prior claim; otherwise interrupted | needs_attention + quarantine |
| queued | queued/running | bounded cleanup; persist intent; recovery-close Run; interrupted | persist intent; recovery-close Run; interrupted | needs_attention; do not close Run |
| queued | natural-terminal | never relaunch; completed only after adapter-required cleanup verification | completed | needs_attention if adapter requires verification |
| queued | recovery-closed-terminal | verify matching event; interrupted | verify matching event; interrupted | needs_attention |
| claimed/running | absent | cleanup; interrupted only after verified stop | interrupted, no P5 result | needs_attention |
| claimed/running | queued/running | cleanup; persist intent; recovery-close Run; interrupted | persist intent; recovery-close Run; interrupted | needs_attention; do not close Run |
| claimed/running | natural-terminal | cleanup/verify; then completed if no recovery intent | completed only if no recovery intent | needs_attention |
| claimed/running | recovery-closed-terminal | matching event → interrupted | matching event → interrupted | needs_attention |
| interrupted | absent | cleanup/verify; remain interrupted | remain interrupted, no state rewrite | needs_attention |
| interrupted | queued/running | cleanup and finish same recovery operation; remain interrupted | finish same recovery operation; remain interrupted | needs_attention |
| interrupted | natural-terminal | completed only if no recovery intent; otherwise needs_attention | completed only if no recovery intent; otherwise needs_attention | needs_attention |
| interrupted | recovery-closed-terminal | matching event → remain interrupted | matching event → remain interrupted | needs_attention |
| needs_attention | any | read-only revalidate; remain quarantined pending operator | read-only revalidate; remain quarantined pending operator | remain quarantined |

A task with recovery intent is never mapped to completed merely because its Run is terminal. Matching recovery marker/event means interrupted. Intent + active Run resumes cleanup and the same recovery operation. Intent with absent Run or marker/event mismatch means needs_attention. Only a natural terminal Run with no recovery intent/marker maps to completed.

Ordered procedure:
1. Acquire exclusive host owner lock before HTTP acceptance, workers or recovery writes.
2. Validate authoritative task records, immutable snapshots, P5 Runs, recovery events and executor bindings; rebuild derived indexes; preserve/quarantine corrupt records.
3. Recover enqueue boundaries per §7.1: ignore uncommitted orphan snapshots; committed task records remain authoritative if indexes are absent.
4. Scan the complete task set above, plus prepared P5 recovery events and executor bindings not associated with a terminal verified task.
5. Read frozen run_id and matching recovery intent/event. Never dispatch a queued task with linked Run or persisted dispatch intent.
6. Inspect exact executor binding: present → bounded cleanup and verify; absent-and-verified → continue; unverifiable → needs_attention/quarantine, do not close Run or allow retry.
7. For queued/running Run requiring interruption, persist unique Task recovery intent (recovery_event_id, operation_id, actor=system-recovery, reason, prior task state, run_id, created_at) before P5 recovery. Call recover_active_run with same IDs and expected_updated_at. After P5 marker/event commit, set Task interrupted with same IDs. For absent Run, set interrupted only after executor absence is verified.
8. Crash after intent/before Run close resumes same intent. Crash after Run close/before Task update sees Run marker and MUST set interrupted, never completed. Crash after Task update verifies Run/event consistency and leaves interrupted unchanged. Marker/event mismatch → needs_attention.
9. Natural terminal Run with no recovery intent maps completed only after adapter-required executor reconciliation. Do not alter P5 evidence.
10. Queued task with no linked Run and no dispatch intent remains queued and may be claimed only after recovery completes. Queued task with linked Run/dispatch intent is reconciled by run_id, never dispatched again.
11. Complete recovery before worker claims or new enqueue requests; unresolved plan quarantine remains active.

No lease expiry sweep may steal/redispatch while owner process lives. Exclusive host owner lock is recovery authority; UTC is audit only.
### 8.4 Operator-only revalidation and quarantine release

A needs_attention task quarantines its plan. Ordinary start/retry APIs, worker claims and automatic startup recovery cannot clear quarantine.

Provide a privileged operator-only action, e.g. revalidate_quarantined_task(task_id, operator, reason, expected_task_version):
1. Require operator role, reason, optimistic task-version check and explicit task/plan/run identifiers.
2. Perform read-only checks: task/snapshot/P5 Run/recovery-event consistency; exact executor binding; verify no matching LocalProcess group or Docker container remains; no active P5 Run; plan/case fingerprints and storage integrity.
3. Any inconclusive check retains needs_attention/quarantine and appends an operator revalidation failure event.
4. If all checks pass, append durable operator-resolution event (operator, reason, observations, adapter, timestamps, prior quarantine reason and recovery IDs), then atomically transition to interrupted if execution was interrupted, or failed only if no P5 Run was ever created and failure was pre-dispatch. Clear quarantine in same authoritative commit or recoverable intent/commit protocol.
5. Recovery-closed Run always resolves to interrupted, never completed. A later retry is separate and revalidates fingerprints.
6. Idempotent by operator_resolution_id. Cannot delete/change P5 evidence or mutate terminal P5 Run.
7. Operator cannot supply arbitrary PIDs, container names, shell or cleanup commands; trusted adapter resolves exact resources from persisted run ownership metadata.

### 8.5 Graceful shutdown

Stop accepting new task starts, stop workers from claiming queued tasks, and wait a bounded configured grace period. Workers that finish persist P5 terminal + task terminal. Workers still executing at deadline are not marked cancelled; process exits and the next owner performs the same orphan cleanup/recovery algorithm. Never release host owner lock while worker threads or child executors are still running; if forced termination is unavoidable, process exit releases the OS lock and startup recovery must quarantine any executor whose termination cannot be verified.

### 8.6 Worker exception after P5 Run creation

An exception from VerificationRunService.execute is not automatically a task failure. The worker inspects the frozen run_id and executor binding:
- If no P5 Run was persisted and no executor was launched, mark task failed with a bounded diagnostic.
- If a Run exists in queued/running, use the same cleanup + recovery-intent + P5 recovery protocol in §8.3; task becomes interrupted only after safe reconciliation.
- If executor termination or Run/event consistency cannot be proven, mark needs_attention and quarantine.
- If Run is naturally terminal, reconcile task completed from P5 state and evidence.
- Never mark task failed while a linked P5 Run remains active or an executor may still be running.

## 9. HTTP API contract

Use one consistent namespace:
- `POST /api/projects/{project_id}/quality-assets/execution-tasks` with plan_id and optional Idempotency-Key.
- `GET /api/projects/{project_id}/quality-assets/execution-tasks/{task_id}`.
- `GET /api/projects/{project_id}/quality-assets/execution-tasks?plan_id=...` for plan history, stable order by attempt_number ascending then created_at; bounded page size and cursor/offset.
- `POST /api/projects/{project_id}/quality-assets/execution-tasks/{task_id}/retry` for explicit retry; requires Idempotency-Key.
- `POST /api/projects/{project_id}/quality-assets/execution-tasks/{task_id}/revalidate` is operator-only and requires operator_resolution_id.

Responses:
- 202: snapshot/task durably persisted; include task summary, task status URL in `Location`, and initial state.
- 409: active task, stale/retired plan, fingerprint conflict, idempotency-key mismatch, quarantined plan; return structured reason and active_task summary where authorized.
- 400: malformed request/invalid identifier format.
- 404: unknown or cross-project project/plan/task/run; do not reveal cross-project existence.
- 429/503: bounded queue full or service stopping/not accepting tasks; no task is accepted.
- 500/503: storage/recovery integrity failure; return safe correlation ID, never internal paths/secrets.
- Retry without Idempotency-Key: 400; active/quarantined/stale retry: 409 with structured reason_code and retry_eligible=false.
- Operator revalidation unauthorized: 403; inconclusive checks: 409 with quarantine retained; success: 200 with resolution event reference.

The 202 guarantee is made only after snapshot, task, attempt allocation, and lookup/index binding are durably committed (atomic file replacement + required fsync semantics). If the HTTP response is lost after commit, client repeats the same Idempotency-Key to retrieve the original task. API Run summaries must be sanitized; no host paths, secret values, raw environment, or unsafe diagnostics.

## 10. Storage and audit

- Project-scoped task root; strict task/run ID validation; reject symlinked directories/files and path traversal.
- Authoritative task-state records define the commit boundary; immutable snapshots are separate; plan/idempotency indexes are derived and rebuildable, never sole proof of task existence/attempt allocation.
- Atomic durable writes, fsync file and containing directory where supported, safe replace, per-record version checks. Document OS-specific durability guarantees and reject unsupported filesystems at startup.
- Immutable request snapshot separated from mutable state/event journal. P5 recovery events live in a dedicated P5 repository namespace and use the prepared→Run-marker→committed protocol in §8.1.
- Orphan snapshot cleanup is delayed and reference-checked; uncommitted snapshots consume no attempts. Recovery marker/event mismatch or corrupt authoritative task record is preserved and quarantined.
- Preserve corrupt records; never delete or overwrite evidence to make recovery pass.
- Task events include actor, timestamp, prior/new state, reason code, worker_id/lease_epoch, recovery_event_id, recovery_operation_id, operator_resolution_id and safe bounded diagnostics.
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
- **Recovery crash semantics:** crash after Task intent/before Run close; after Run close/before Task interrupted; after Task interrupted. Recovery-closed Run must always restore Task interrupted, never completed.
- **Full recovery matrix:** queued/claimed/running/interrupted/needs_attention × Run absent/queued/running/natural-terminal/recovery-closed × executor present/verified-absent/unverifiable.
- **Crash matrix:** before enqueue commit; after commit before HTTP response; after claim; after run_id binding; after P5 queued Run creation; after Run becomes running; during LocalProcess/Docker execution; after P5 terminal reconciliation before task terminal write; recovery crash after P5 recovery before Task write.
- **P5 recovery:** queued→error only via recovery API; running→error; expected_updated_at conflict; linkage preserved; terminal immutability; prepared/committed recovery event and Run-marker parity; nullable started_at/execution_id only for recovery-closed queued Run; legacy compatibility.
- **Legacy entrypoint isolation:** after durable lifecycle activation, old synchronous start() and all direct callers are disabled/delegated; queued/claimed/running/quarantine cannot produce a legacy Run or duplicate attempt.
- **Orphan cleanup:** LocalProcess process-group identity and PID reuse; Docker exact ownership labels; cleanup timeout/failure produces needs_attention and blocks retry; no unrelated process/container touched.
- **Enqueue commit:** crash after snapshot/before task commit leaves orphan snapshot only and no consumed attempt; crash after task commit/before index update rebuilds index and retains attempt; crash before response resolves via idempotency key.
- **Attempts:** baseline P5 plan-linked attempts 1..N → next task N+1; crash after task commit leaves a gap and next attempt N+2; crash before commit consumes no attempt; concurrent enqueue creates one active task; never reuse run_id.
- **HTTP/idempotency:** 202 quick return with blocked executor and durable Location; duplicate active start 409; repeated key returns same task after completion; key mismatch 409; retry idempotency; pagination/order; 400/403/404/409/429/503; project isolation.
- **Operator resolution:** needs_attention cannot be cleared by retry/startup; operator revalidation success/failure, authorization, audit, idempotency and quarantine release.
- **Worker exceptions:** before Run creation → failed; after Run creation → cleanup/recovery; never failed while active Run/executor may remain.
- **Semantics:** natural P5 terminal maps completed only without recovery intent/marker; recovery-closed Run maps interrupted; pre-Run failures map failed; completed never implies passed; no cancellation enum/route.
- **Storage/security:** atomic writes/fsync, corrupt record preservation, symlink/path traversal rejection, version conflicts, diagnostics redaction, graceful shutdown.
- P5 integration: exact frozen revision/case/fingerprint linkage, JUnit reconciliation, artifacts, no executor fallback, legacy P5 compatibility.
- Run targeted tests and complete `scripts/verification/run-tests.sh`, preflight and postflight; report opt-in Docker/RuoYi skips explicitly.
- Claude Code is read-only independent verifier only; it must not modify source files.

## 13. Explicit non-goals and constraints

- No new executor, report, result, artifact, or quality-gate framework.
- No multi-process/multi-host/NFS guarantee; one service process per local data directory only.
- No automatic retry or re-execution after crash.
- When durable lifecycle is enabled, legacy synchronous RegressionPlanExecutionService.start() and all direct callers are disabled or routed through durable enqueue. Historical P5 Runs remain readable and count toward attempts; no parallel sync path creates Runs.
- Operator revalidation is privileged quarantine resolution, not retry or arbitrary executor cleanup.
- No cancellation states, endpoint, or UI in this release.
- No arbitrary shell command, image, mount, environment, or executor configuration from browser input.
- No claim that task completion means all test cases passed.
- If executor orphan cleanup cannot be proven, quarantine and require operator resolution; do not allow a new attempt.

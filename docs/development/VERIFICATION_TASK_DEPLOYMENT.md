# Verification Task Deployment

QEP and qe-monitor exchange immutable verification tasks, append-only events, evidence metadata, and structured reports through the configured local task transport.

## QEP responsibilities

QEP validates a confirmed requirement version, resolves the registered project repository, verifies the base and target Commit SHAs, computes the Diff, stores the immutable task in PostgreSQL, and dispatches the versioned task document.

## qe-monitor responsibilities

qe-monitor validates the task schema and all digests, fetches the exact commits, recomputes the Diff, prepares an isolated checkout at target_commit_sha, runs the configured external Claude Code executor, and returns events and a structured report.

## Task identity

The task binds project_id, task_id, repository_url, base_commit_sha, target_commit_sha, requirement_snapshot, code_change, and task_sha256. The requirement and Diff snapshots are immutable.

The task contains the confirmed requirement snapshot and exact code change. Execution instructions are maintained internally by the execution adapter.

## CI-gated automatic handoff (planned Stage 3)

The current online operating workflow is Stage 2: a user opens the independent-verification page, pastes the prompt, and manually starts the run. Stage 3 is planned and must not be treated as an already deployed capability.

When Stage 3 is implemented, the deployment contract is:

1. **Webhook intake:** receive GitHub check/workflow status notifications and retain delivery identity for deduplication. Webhook payloads are triggers for reconciliation, not authoritative gate decisions.
2. **Exact-SHA reconciliation:** query GitHub's authoritative Check Runs/status for the exact repository and target_commit_sha. Apply an explicit required-check policy tied to the repository/workflow configuration.
3. **Fail-closed gate:** dispatch only when every required check has completed with conclusion `success`. Pending, queued, in-progress, missing, unknown, failure, cancelled, timed-out, or action-required states block dispatch. A blocked prerequisite creates no Claude task, VerificationRun, or VerificationReport.
4. **Race protection:** reconcile out-of-order and redelivered webhooks against current authoritative state; recheck immediately before enqueue. Deduplicate by delivery ID and enforce logical task idempotency using repository, target SHA, requirement snapshot digest, Diff digest, and gate-policy version.
5. **Prompt generation:** generate the prompt from the immutable requirement snapshot and exact Diff. Persist prompt template/version and digest as provenance. Do not accept mutable branch state or manually pasted text as a substitute on the automatic path.
6. **Generation/transport failure:** do not dispatch and do not create a verification report. Record an operational error and permit controlled retry. A manual recovery action is allowed only after revalidating successful CI for the exact target SHA.

The existing Stage 2 manual page remains the operational fallback after Stage 3 rollout, subject to the same CI-success prerequisite when used to recover the gated flow. It is not an implicit override for pending, failed, or unknown CI.

## Deployment invariants

- QEP and qe-monitor use the same absolute Inbox path.
- The Inbox is accessible only to the QEP service identity and qe-monitor service identity.
- The execution engine runs as a dedicated unprivileged account.
- Provider credentials are injected by the service manager and are not included in task files or reports.
- Task inputs are immutable; events are append-only.
- Each retry uses a new run_id.
- Execution status and verification verdict are distinct.
- GitHub Actions owns repeatable deterministic checks; Claude Code provides independent complementary verification.
- Final acceptance remains a QEP user decision.

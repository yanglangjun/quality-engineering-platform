# ADR-004: CI-Gated Independent Verification Handoff

- **Status:** Proposed
- **Decision scope:** The planned automatic handoff from GitHub Actions to independent Claude Code verification.
- **Current production stage:** Stage 2 (manual prompt submission and manual trigger).

## Context

GitHub Actions and Claude Code serve complementary purposes. CI is not intended to replace independent verification; it moves repeatable, deterministic standard checks into an automated stage. Claude Code provides an independent follow-up that analyses the confirmed requirement snapshot and exact code Diff, derives verification scope, performs additional checks, and reports evidence.

> 我用 CI 不是代替测试验收的，只是把测试的一部分标准工作提到 CI 环节，Claude Code 测试是对 CI 的补充或者说接力，不是平替。

The current online workflow is a manually operated independent-verification page: a person pastes the prompt and clicks to start the test. This makes the CI prerequisite depend on operator discipline. It is possible to start Claude while upstream CI is still pending; this has occurred for target commits `43282264d8426b32cd6d8161d3c4eb1b8881d25d` and `ba7e59b09c39f482d34b257ab936f8400c26179b`, where the independent run began while upstream CI was pending and its report was marked FAIL (the CI failure indicator was 0/1 at the time).

The intended evolution is to generate the execution prompt from the Diff, receive GitHub webhook notifications, and let system-enforced CI success—not a human remembering to wait—control dispatch.

## Decision

Introduce a CI-gated automatic handoff as Stage 3. It supplements, and does not replace, the existing independent verification capability.

### 1. Trigger and identity

- GitHub webhook delivery is the automatic trigger; a person clicking the independent-test page is not the automatic trigger.
- Every handoff is bound to the exact repository identity and full `target_commit_sha`, plus the applicable requirement snapshot, Diff, required-check policy, and policy version.
- A webhook is a notification to reconcile state, not authoritative proof that CI is complete.

### 2. Strict CI gate

Automatic dispatch is permitted only when the authoritative GitHub check state for the exact target SHA proves that every required check has completed with `success`.

If any required check is `pending`, `queued`, `in_progress`, missing, unknown, or has a non-success conclusion (including `failure`, `cancelled`, `timed_out`, or `action_required`):

- do not enqueue or dispatch a Claude task;
- do not start a VerificationRun;
- do not create a VerificationReport.

This is a pre-dispatch gate, not a run that starts and is later labelled BLOCKED. A failed or incomplete CI prerequisite must not produce a Claude verification report.

### 3. Out-of-order delivery, retries, and idempotency

- Deduplicate webhook deliveries by GitHub delivery ID.
- On receipt, query GitHub's authoritative check-runs/status data for the exact target SHA and the configured required-check set. Do not trust an event payload's potentially stale success state.
- Reconcile the complete required-check set. A stale success event must not override a currently pending, failed, missing, or unknown required check.
- Recheck the gate immediately before enqueue/dispatch.
- Enforce idempotency for a logical handoff, keyed at minimum by repository, target SHA, requirement-snapshot digest, Diff digest, and gate-policy version (or an equivalent immutable task identity). Redelivery must not create duplicate tasks or runs.
- If state is ambiguous or stale, fail closed: do not dispatch; await a later webhook or a reconciliation retry.

### 4. Diff-derived prompt

The automatic path generates the Claude execution prompt from the immutable confirmed requirement snapshot and exact Diff associated with the task. The user should not need to paste a per-run prompt.

Record the prompt template/version and generated prompt digest in task/run provenance. Prompt generation must not silently substitute a branch HEAD, a different Diff, or mutable requirement content.

If the Diff is unavailable or prompt generation fails, do not dispatch and do not create a verification report. Record an operational failure and permit a controlled retry. A manual recovery action may be offered only after the CI gate has been independently revalidated as successful.

### 5. Manual path and rollout stages

- **Stage 1 — early manual testing:** the operator ran Claude Code tests locally by hand.
- **Stage 2 — current online workflow:** qe-monitor is integrated with QEP; the independent-verification page requires a person to paste the prompt and click to trigger execution. This is the current production operating stage.
- **Stage 3 — planned automatic handoff:** Diff-derived prompt generation, GitHub webhook trigger, authoritative CI-success gate, and idempotent automatic dispatch.

The Stage 2 manual entry remains available as an operational fallback after Stage 3 is introduced. A fallback used as part of the gated workflow must still verify CI success before dispatch; it is not an implicit bypass for pending, failed, or unknown CI. Any future proposal to permit an explicit override would require a separate decision and must not be conflated with the strict automatic gate.

## Consequences

- CI remains responsible for repeatable deterministic checks.
- Claude Code remains an independent complementary verifier, not a replacement for CI.
- The handoff becomes a system-enforced state transition rather than an operator convention.
- Webhook reconciliation, required-check policy, idempotency, prompt provenance, and operational retry become deployment-critical contracts.
- The user retains the final acceptance decision. Neither CI nor Claude Code can accept a change on the user's behalf.

## Acceptance criteria for the future implementation

1. A non-success, pending, missing, or unknown required CI check causes zero Claude dispatches, zero VerificationRuns, and zero VerificationReports.
2. A success notification is reconciled against authoritative state for the exact target SHA before dispatch.
3. Duplicate and out-of-order webhook deliveries cannot create duplicate runs or bypass the gate.
4. The generated prompt is demonstrably bound to the immutable requirement snapshot and exact Diff.
5. Prompt-generation failure does not create a verification report and can be retried safely.
6. The manual route remains available as a gated fallback, and the final acceptance authority remains the user.

# Acceptance Contract

> Contract owner: ChatGPT (repository maintainer)
> Acceptance executor: Claude Code (DeepSeek API)
> Decision owner: repository owner
> Contract branch: `main`
> Current round: Manual Claude independent-verification integration and P5 result workbench
> Target commit: `6ea90e9dbe6188a86866329c0acb385f78175a7c`
> Comparison baseline: `5c6093e606983ec79e9a707512bac742126a9f2f`
> CI run: `52919429119` — 545 passed, 3 skipped
> Contract date: 2026-12-31

This contract supersedes the prior Stage 1B acceptance round for this verification task only. Do not silently change the target SHA or broaden the expected change scope. The target is the implementation commit above; this contract update is a separate commit.

## 1. Round objective

Independently verify the QEP manual Claude task quality-hardening and result-productization increment:

1. Harden the QEP-to-qe-monitor shared-inbox boundary and validate task/event/report data.
2. Persist Claude independent-verification records separately from reusable test assets and P5 platform execution records.
3. Expose project-scoped independent-verification history, report details and append-only human decisions.
4. Expose the existing P5 VerificationRun, TestCaseResult, TestReport, ExecutionRecord and ArtifactRecord data through a separate read-only result workbench.
5. Preserve the distinction between task lifecycle, runtime execution status, agent verdict and human acceptance decision.

The target must not turn an external Claude report into synthetic P5 test-case outcomes.

## 2. Exact change boundary

Compare `5c6093e606983ec79e9a707512bac742126a9f2f..6ea90e9dbe6188a86866329c0acb385f78175a7c`.

Expected changed paths (exactly 12):

- `README.md`
- `backend/quality-engine/src/api_discovery/verification/__init__.py`
- `backend/quality-engine/src/api_discovery/verification/independent.py`
- `backend/quality-engine/src/api_discovery/web/server.py`
- `backend/quality-engine/src/api_discovery/web/static/index.html`
- `backend/quality-engine/tests/unit/test_independent_verification_api.py`
- `backend/quality-engine/tests/unit/test_independent_verifications.py`
- `backend/quality-engine/tests/unit/test_manual_claude_task_api.py`
- `backend/quality-engine/tests/unit/test_p5_verification_results_api.py`
- `docs/PRODUCT_DELIVERY_PLAN.md`
- `docs/development/CLAUDE_TASK_INBOX_DEPLOYMENT.md`
- `docs/product/MANUAL_CLAUDE_VERIFICATION_INTEGRATION.md`

No qe-monitor or QE collaboration contract repository changes are expected in this round. No database migration, React migration, execution-launch feature, new external provider call or private-repository credential feature is in scope.

## 3. Acceptance procedure

Run the repository's standard independent verifier against the exact target:

```text
/verify-commit 6ea90e9dbe6188a86866329c0acb385f78175a7c
```

The review is read-only. Do not modify files, fix issues, stage, commit, push, create/switch branches, change Git refs, or alter the external `.workspace/ruoyi` checkout. Do not make real DeepSeek/Anthropic API calls or start/stop system services.

Use the existing verifier's standard procedure; do not duplicate its generic preflight/test steps in this contract. Record the exact target SHA, final result and evidence in the acceptance report.

## 4. Required independent checks

### A. Shared inbox and report contract

- An explicitly configured `QE_COLLABORATION_TASK_INBOX` must be non-empty and absolute; empty/relative configuration fails closed.
- The immutable task snapshot retains the four business inputs, exact prompt snapshot and SHA-256, full Commit SHA, schema version and queued initial status.
- URL/ref validation rejects credential-bearing URLs, malformed repository paths and unsafe Git refs.
- Request media type, same-origin checks and the byte-size limit are enforced.
- Event JSONL rejects malformed/non-object records, invalid IDs/status/timestamps/details and mismatched task identity with controlled errors.
- Report parsing accepts the actual qe-monitor Agent SDK producer's `test_verdict` field and the legacy `verdict` alias. Do not silently map PASS_WITH_WARNINGS to PASS.
- Report task/repository/branch/commit/prompt-hash provenance matches the immutable task snapshot.
- Temporary files are not treated as tasks; task publication and report publication are atomic.

### B. Independent-verification persistence

- Each external task maps idempotently to one durable IndependentVerificationRecord.
- Preserve repository URL, branch, exact target SHA, exact prompt snapshot/hash, project association when exactly one registered project matches, task ID, event history, report snapshot and provider/model metadata.
- Task event history and human decision history are append-only; changed task snapshots, event rewrites or report rewrites are rejected.
- Task status, execution status, agent verdict and human decision remain distinct.
- Human decisions cannot be set by the agent; negative/follow-up decisions require a note and are only available after a terminal task with a published report.
- Unmatched project tasks remain explicitly unassociated; do not guess a project.
- The history list synchronizes available task snapshots/events/reports from the shared inbox and remains queryable after browser refresh.
- Claude findings/evidence do not create TestScenario, TestCase, TestCaseResult, TestReport, P6 Finding or a synthetic VerificationRun.

### C. P5 formal verification results

- Project-scoped list/detail APIs expose persisted VerificationRun, ExecutionRecord, TestCaseResult, TestReport and ArtifactRecord records.
- Per-case outcomes remain distinct from process execution status and run lifecycle.
- Artifact download checks project/run/artifact ownership, normalized relative paths, symlink boundaries, regular-file type, size and SHA-256.
- P5 results are displayed in a separate browser workbench from both the Test Asset Library and Claude Independent Verification History.
- No execution launch or fake/mock result is enabled by this read-only workbench.

### D. Browser workflow

- Claude task submission disables duplicate submissions and stale polling responses cannot overwrite a newer task.
- Task ID can be restored/re-queried after refresh or timeout; prompt hash and target revision remain visible.
- Independent-verification history/detail shows task status, verdict, findings/evidence provenance and human decision history separately.
- P5 result list/detail shows per-case outcomes, report provenance, execution metadata and verified artifact download links.
- Loading, empty, unavailable, invalid and server-error states are visible.
- User-provided report text is rendered as text, not executable HTML.

### E. Tests and documentation

- Review the new unit/API tests and their boundary coverage.
- Confirm the deployment guide documents the actual task, event, report, permission and artifact-root contracts.
- Confirm the product plan distinguishes test assets, external independent verification and P5 formal execution results.
- Confirm the README does not describe Claude agent conclusions as authoritative platform test outcomes.

## 5. CI evidence

The target commit's GitHub Actions run `52919429119` completed successfully with:

- 545 passed
- 3 skipped
- 0 failed

Treat this as deterministic CI evidence only. It does not prove a live qe-monitor/DeepSeek integration or a browser session against the user's running QEP instance. Do not claim those runtime checks were executed in this review.

## 6. Final result

Return exactly one of PASS, PASS_WITH_WARNINGS, FAIL or BLOCKED, with concise evidence and any remaining findings. The repository owner makes the final acceptance decision.

After acceptance, a separate local deployment/real-task smoke test is still required against the user's configured QEP 8765 and qe-monitor service. Preserve all existing local uncommitted changes; do not overwrite or clean the user's working tree as part of this review.

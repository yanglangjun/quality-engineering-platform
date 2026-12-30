# Acceptance Contract

> Contract owner: ChatGPT (repository maintainer)
> Acceptance executor: Claude Code (DeepSeek API)
> Decision owner: repository owner
> Contract branch: `main`
> Current round: Stage 1B — product, domain, architecture and target data-model documentation
> Target commit: `7737cfa482a281892099835b198ad87c676ad2c6`
> Comparison baseline: `f5afe51463f1348b1f18831a702d6739c7bd9678`
> Contract date: 2026-12-30
> Contract timestamp: see the commit timestamp; report filenames use UTC timestamps.

This file is the executable acceptance contract for the current round. Do not silently change the target SHA or broaden the scope. A new round must update this file on `main` before Claude starts that round.

## 1. Round objective

Independently verify that Stage 1B is a documentation-only architecture and data-model calibration, that its claims match the repository's actual implementation, and that it provides a sound boundary for the later PostgreSQL migration.

Stage 2 (PostgreSQL implementation) is **blocked** until this round is reported PASS and the repository owner explicitly authorizes continuation.

## 2. Scope and constraints

- Verify the exact target commit above, not merely the current branch tip.
- Compare `f5afe51..7737cfa` (use the full SHAs above).
- Expected changed-file scope: exactly 12 Markdown files, including two new architecture documents; no deleted files and no source, test, SQL, CI, Docker, deployment or other runtime configuration changes.
- Check the architecture, current implementation inventory, API/test traceability, persistence inventory, FindingEvent-derived lifecycle, PostgreSQL target boundaries, tenant/workspace decisions, external executor resource reconciliation, and serial Stage 2–8 roadmap.
- Treat target architecture and future domain models as plans, not implemented functionality.
- Do not modify files, fix issues, stage, commit, push, create/switch branches, or alter the external `.workspace/ruoyi` checkout.
- Do not rerun the full pytest suite as part of this documentation-only independent review. Use exact-SHA CI evidence below.
- Small non-blocking editorial suggestions must not prevent PASS.

## 3. Acceptance items

For every item, execute the command and record the exact command, unedited stdout/stderr, and process exit code in the report. If a command is unavailable, record that fact and the attempted command; do not fabricate output.

### A1 — Synchronize and establish the exact revision

**Commands**

```bash
git fetch origin main
git switch main
git pull --ff-only origin main
git status --short --branch
git rev-parse HEAD
git rev-parse 7737cfa482a281892099835b198ad87c676ad2c6^{commit}
```

**Expected**

- Current branch is `main`.
- Working tree is clean before review.
- Target SHA resolves exactly to `7737cfa482a281892099835b198ad87c676ad2c6`.
- Record the current main HEAD separately; it may be newer than the target after this contract is pushed.

### A2 — Verify the change boundary

**Commands**

```bash
git diff --check f5afe51463f1348b1f18831a702d6739c7bd9678 7737cfa482a281892099835b198ad87c676ad2c6
git diff --name-status f5afe51463f1348b1f18831a702d6739c7bd9678 7737cfa482a281892099835b198ad87c676ad2c6
git diff --stat f5afe51463f1348b1f18831a702d6739c7bd9678 7737cfa482a281892099835b198ad87c676ad2c6
```

**Expected**

- `git diff --check` exits 0.
- Exactly 12 changed paths, all `.md`; two are added architecture documents, no paths are deleted.
- No code, test, CI, SQL, Docker, deployment or runtime configuration changes.

### A3 — Run the independent acceptance procedure

**Command (Claude Code custom command)**

```text
/verify-commit 7737cfa482a281892099835b198ad87c676ad2c6
```

**Expected**

- The verifier reviews the exact target SHA and the Stage 1B-specific requirements in this contract.
- Final result is explicitly PASS, FAIL or BLOCKED.
- The review is read-only. No project file or Git ref is changed by the verifier.
- Record the verifier's complete final report (or a faithful verbatim capture) in the acceptance report. For this interactive custom command, record the process exit code as `N/A — Claude Code command` if no shell exit code is exposed; never invent one.

The review must specifically establish:

1. The two new architecture documents are linked and terminology is consistent.
2. Current backend, API, frontend and test claims match the actual code; no planned capability is described as implemented.
3. Finding lifecycle is accurately described as derived from append-only FindingEvent records, not as an existing independent Finding record family.
4. Execution launch, P6 Web exposure, React frontend, Agent Runtime, Knowledge/Intelligence, SaaS and multi-tenant implementation are not overstated.
5. `QE_VERIFICATION_ROOT`, `verification/` and `verification-records/` are correctly distinguished; artifact bytes, RuoYi SUT checkout and executor resource ownership boundaries are accurate.
6. PostgreSQL target schema and migration boundaries address transaction consistency, append-only history, concurrency, recovery, resource ownership and tenant/workspace boundaries without claiming future models already exist.
7. Stage 1B and Stages 2–8 remain strictly serial; PostgreSQL implementation has not started.

### A4 — Confirm exact-SHA GitHub Actions evidence

**Command**

```bash
gh run list --commit 7737cfa482a281892099835b198ad87c676ad2c6 --event push --json databaseId,name,status,conclusion,headSha,event,url
```

**Expected**

- A GitHub Actions run exists for the exact target SHA and `push` event.
- Workflow name is `Quality Engine Tests`; conclusion is `success`.
- Expected known run: [#52694299796](https://github.com/yanglangjun/quality-engineering-platform/actions/runs/52694299796).
- The report must distinguish the target commit's CI from CI triggered later by the contract/report commits.
- If `gh` is unavailable or unauthenticated, record its raw output and exit code, then independently inspect the exact run URL in GitHub and record the displayed run ID, head SHA, event and conclusion.

## 4. Overall decision rules

- **PASS**: A1–A4 are satisfied; no material factual, architectural, scope or safety blocker remains.
- **FAIL**: At least one material requirement is demonstrably false or the target changes exceed the documented scope.
- **BLOCKED**: Required evidence cannot be obtained or the review cannot be completed safely.
- Non-blocking recommendations are listed separately and do not change PASS to FAIL.
- Claude provides an assessment only. The repository owner makes the final continue/revert decision.
- A PASS does not itself authorize Stage 2. Wait for explicit owner approval.

## 5. Required report

Create `reports/acceptance-YYYY-MM-DDTHH-mm-ssZ.md` using the actual UTC time when the report is created (seconds precision). Example: `reports/acceptance-2026-12-30T12-34-56Z.md`. Record the same instant in the report metadata as ISO 8601 UTC (`YYYY-MM-DDTHH:mm:ssZ`). If a same-second collision occurs, use the documented rerun suffix.

The report must contain:

1. Report date/time and executor identity/model.
2. Contract path and contract commit SHA.
3. Target SHA, comparison baseline SHA, current main HEAD and branch.
4. Overall result: PASS / FAIL / BLOCKED.
5. One section per A1–A4 with:
   - item ID and result;
   - exact command/invocation;
   - raw, unedited stdout and stderr (separately where possible);
   - process exit code, or explicit N/A reason for interactive commands;
   - concise interpretation against expected output.
6. Stage 1B-specific review findings, with file/line references where possible.
7. Blocking issues and non-blocking recommendations, clearly separated.
8. CI run URL, run ID, event, exact head SHA and conclusion.
9. Explicit read-only declaration: no project files modified; no stage/commit/push; no branch changes; no SUT checkout changes.
10. Final rationale and any owner decision still required.

Use the template in `reports/README.md`. Preserve raw output; do not replace it with summaries. Redact secrets/tokens if unexpectedly emitted, and state that redaction occurred.

## 6. Handoff sequence

1. ChatGPT updates this contract and pushes it to `main`.
2. Claude fetches the latest `main`, reads this contract, then performs the review and writes the report.
3. Claude commits and pushes the report (and only report-related files) to `main`.
4. Wait for CI triggered by that push to finish.
5. ChatGPT reads the report and exact-SHA CI evidence, then updates the next contract only after the owner decides.
6. The owner explicitly authorizes continuation or performs a revert. No participant force-pushes or rewrites shared history.

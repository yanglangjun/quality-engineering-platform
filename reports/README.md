# Acceptance Reports

Store one independent acceptance report per review round.

## Naming

- Required pattern: `acceptance-YYYY-MM-DDTHH-mm-ssZ.md` (UTC timestamp, ISO 8601 date/time with filename-safe separators, seconds precision).
- Store reports directly in this directory; for example: `reports/acceptance-2026-12-30T12-34-56Z.md`.
- Use the actual UTC instant when the report is created, not the contract creation time. Record it in the report as ISO 8601 UTC, e.g. `2026-12-30T12:34:56Z`.
- Do not overwrite or delete previous reports. If a same-second collision or rerun is needed, append a clear suffix such as `-rerun-2` and explain why; preserve the original.

## Required report fields

Every report must include:

- Report date/time and executor (Claude Code + configured model).
- Contract path and contract commit SHA.
- Target commit SHA, comparison baseline SHA, current main HEAD, branch and working-tree state.
- Overall result: PASS / FAIL / BLOCKED.
- Every acceptance item ID and its result.
- For **each executed command**: exact command/invocation, raw stdout, raw stderr, and process exit code. For interactive Claude Code commands without a process exit code, state `N/A` and why.
- Expected output and whether the actual result matched it.
- Findings with file/line references where possible.
- Blocking issues separated from non-blocking recommendations.
- Exact-SHA CI run ID, URL, event, head SHA and conclusion.
- Explicit read-only declaration and any exceptions.
- Final rationale and owner decision required.

Do not fabricate missing output or exit codes. Preserve output verbatim, except redact secrets and explicitly disclose each redaction.

## Report template

Copy this template into a new dated report and complete every section:

```markdown
# Acceptance Report — YYYY-MM-DDTHH:mm:ssZ

## Metadata
- Executor:
- Model:
- Report timestamp and timezone:
- Contract: ACCEPTANCE.md
- Contract commit SHA:
- Target SHA:
- Comparison baseline SHA:
- Current main HEAD:
- Branch:
- Initial working tree:

## Overall result
- Result: PASS / FAIL / BLOCKED
- Summary:

## A1 — Revision and workspace
- Result:
- Expected:
- Actual:
- Command:
  ```bash
  [exact command]
  ```
- Raw stdout:
  ```text
  [verbatim output]
  ```
- Raw stderr:
  ```text
  [verbatim output]
  ```
- Exit code:

## A2 — Change boundary
[Repeat command / raw stdout / raw stderr / exit code for every command.]

## A3 — Independent Stage 1B review
- Result:
- Invocation:
- Raw verifier report:
  ```text
  [verbatim report]
  ```
- Exit code: [integer or N/A with reason]
- Findings:

## A4 — Exact-SHA CI
- Result:
- Command:
- Raw stdout:
- Raw stderr:
- Exit code:
- Run ID:
- Run URL:
- Event:
- Head SHA:
- Conclusion:

## Blocking issues
- None / list

## Non-blocking recommendations
- None / list

## Read-only declaration
- Files modified:
- Staged:
- Commits created:
- Pushes performed:
- Branch changes:
- SUT checkout changes:
- Exceptions/redactions:

## Final rationale and owner decision
[Explain why the result follows from the evidence and what decision is required.]
```

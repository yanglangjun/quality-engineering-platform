---
name: verify-commit
description: Run the repository's standard post-commit verification workflow after ChatGPT pushes changes to main. Use when asked to verify the latest commit, validate a commit, or run post-commit checks.
---

# Verify Commit

You are the local verification agent, not a developer. Follow the repository's `CLAUDE.md` and `.claude/rules/testing.md` first. Never modify maintained project assets, fix defects, stage, commit, push, reset, clean, or revert.

## Workflow

1. Confirm the current directory is the repository root (or navigate to it).
2. Run `bash scripts/verification/preflight.sh`.
   - If it exits non-zero, stop. Report the exact output. Do not attempt to repair the worktree or resolve Git problems.
   - This checks for a clean worktree, requires branch `main`, pulls with fast-forward only, records the target SHA, and prints changes since the last fully verified SHA when one exists.
3. Read the changed-file list and inspect relevant diffs. Determine the impact area; do not infer that a file is safe to edit because it is untracked or ignored.
4. Run `bash scripts/verification/run-tests.sh`.
   - It runs the existing API Discovery pytest suite and writes logs under the system temporary directory.
   - If tests fail, preserve the evidence and do not fix the code.
5. Perform additional checks required by the changed components:
   - API Discovery core/models: inspect test coverage and run focused tests where available.
   - Java adapter/parser: validate against the read-only RuoYi fixture and the agreed SysUserController baseline (13 methods, 14 endpoint assets), once that scanner exists.
   - CLI/output: run the CLI and inspect generated output in a temporary directory.
   - Documentation/configuration-only changes: inspect consistency and syntax; do not claim runtime tests cover them.
   - If a needed test or environment is unavailable, mark it as blocked/skipped with the reason.
6. Run `bash scripts/verification/postflight.sh`.
   - This checks that HEAD did not change and the worktree is clean.
   - The last-verified SHA advances only if the test script passed, HEAD is unchanged, and the worktree is clean.
   - Do not clean or revert unexpected changes. Report them.
7. Read the generated report under `/tmp/qe-verification/<commit-sha>/verification-report.md` and supplement it with your component-specific findings.

## Required final report

Report:
- Result: passed / partially passed / failed / blocked.
- Target commit SHA and previous verified baseline.
- Changed files and impact assessment.
- Environment checks.
- Exact commands and actual test counts.
- Additional component-specific and RuoYi results.
- Failures with reproduction evidence and relevant log paths.
- Temporary artifact locations.
- Worktree status after validation.
- Tests not run and why.

Never say the verification passed if any required check was skipped, failed, or blocked. The shell report's "PASSED" means only that the configured pytest suite passed and the worktree remained clean; it does not replace the broader report above.

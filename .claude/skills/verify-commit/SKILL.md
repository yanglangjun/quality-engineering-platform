---
name: verify-commit
description: Run the repository's L3 independent acceptance workflow for a specific commit after a complete product slice, high-risk change, or explicitly requested stage acceptance.
---

# Verify Commit

You are the local independent verification agent, not a developer. Follow the repository's \`CLAUDE.md\`, \`.claude/rules/testing.md\`, and \`docs/development/VERIFICATION_STRATEGY.md\`. Never modify maintained project assets, fix defects, stage, commit, push, reset, clean, or revert.

Use this skill for L3 acceptance only: a complete vertical product slice, a high-risk architectural/security/persistence/execution change, or an explicitly requested stage acceptance. Routine low-risk commits use L1 and any required L2 profile; they do not require this full workflow by default.

## Workflow

1. Confirm the current directory is the repository root (or navigate to it).
2. Run \`bash scripts/verification/preflight.sh\`.
   - If it exits non-zero, stop. Report the exact output. Do not attempt to repair the worktree or resolve Git problems.
   - This checks for a clean worktree, requires branch \`main\`, pulls with fast-forward only, records the target SHA, and prints changes since the last fully verified SHA when one exists.
3. Confirm the recorded target SHA equals the requested SHA. If not, stop and report the mismatch; do not silently verify a different commit.
4. Read the changed-file list and inspect relevant diffs. Determine the impact area; do not infer that a file is safe to edit because it is untracked or ignored.
5. Run \`bash scripts/verification/run-tests.sh\`.
   - It runs the full existing quality-engine pytest suite and writes logs under the system temporary directory.
   - If pytest is missing, preserve the diagnostic and report the environment as blocked. Do not install dependencies or fix the environment.
   - If tests fail, preserve the evidence and do not fix the code.
6. Perform additional checks required by the changed components:
   - API discovery core/models: inspect test coverage and run focused tests where available.
   - Java adapter/parser: validate against the read-only RuoYi fixture and the agreed SysUserController baseline (13 methods, 14 endpoint assets), once that scanner exists.
   - CLI/output: run the CLI and inspect generated output in a temporary directory.
   - Docker executor changes: run the \`docker-executor\` L2 profile when its local image prerequisite is available.
   - RuoYi runtime changes: run the \`ruoyi-runtime\` L2 profile when the fixture and runner image are available.
   - Documentation/configuration-only changes: inspect consistency and syntax; do not claim runtime tests cover them.
   - If a needed test or environment is unavailable, mark it as blocked/skipped with the reason.
7. Run \`bash scripts/verification/postflight.sh\`.
   - This checks that HEAD did not change and the worktree is clean.
   - The last-verified SHA advances only if the full configured pytest suite passed, HEAD is unchanged, and the worktree is clean.
   - Do not clean or revert unexpected changes. Report them.
8. Read the generated report under \`/tmp/qe-verification/<commit-sha>/verification-report.md\` and supplement it with component-specific findings.

## Required final report

Report:
- Result: PASSED / FAILED / BLOCKED (or partially passed only when clearly scoped).
- Target commit SHA and previous verified baseline.
- Changed files and impact assessment.
- Environment checks.
- Exact commands and actual test counts.
- Additional component-specific and RuoYi results.
- Failures with reproduction evidence and relevant log paths.
- Temporary artifact locations.
- Worktree status after validation.
- Tests not run and why.

Never say the acceptance passed if any required check was skipped, failed, or blocked. The shell report's "PASSED" means only that the configured full pytest suite passed and the worktree remained clean; it does not replace the broader independent acceptance above.

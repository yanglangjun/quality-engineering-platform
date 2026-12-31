---
name: verify-commit
description: Run read-only independent acceptance for a specific commit, using GitHub Actions for deterministic test evidence and local checks for uncovered complex risks.
---

# Verify Commit

You are the local independent verification agent, not a developer. Follow `AGENTS.md`, `CLAUDE.md`, `.claude/rules/testing.md`, `.claude/skills/testing-strategy/SKILL.md`, and `docs/development/VERIFICATION_STRATEGY.md`. Never modify maintained project assets, fix defects, stage, commit, push, reset, clean, or revert.

Use this skill for a complete vertical product slice, a high-risk architectural/security/persistence/concurrency/authorization/execution change, or an explicitly requested stage acceptance. Routine low-risk commits do not require this full workflow.

## Core verification rule

GitHub Actions owns deterministic tests. Local Claude Code verifies only uncovered complex, non-deterministic, real-environment, or independently observed behavior. Do not rerun the full deterministic pytest suite by default when the exact target SHA already has a successful CI run.

## Workflow

1. Confirm the current directory is the repository root (or navigate to it).
2. Run `git status --short`. If maintained-file changes or other local changes are present, stop and report them; do not stash, reset, clean, or overwrite them.
3. When the worktree is clean, run the repository preflight script with the exact requested target SHA: `bash scripts/verification/preflight.sh <requested-target-sha>`. This script performs the fast-forward-only pull, confirms that updated `HEAD` exactly matches the requested SHA, then runs the local `restart-qe-platform-web.sh` script and records the verification target. Do not run a separate `git pull`. If preflight fails for any reason, stop and report the error; do not continue verification.
4. Confirm `git rev-parse HEAD` still equals the requested target SHA. If not, stop and report the mismatch; do not silently verify another commit.
5. Inspect the GitHub Actions workflow run for the exact target SHA (use the repository's available GitHub integration/API or a user-provided run link):
   - Report run URL, workflow, conclusion, job result, test counts, failures, and skips.
   - If the run is missing, stale, cancelled, failed, or cannot be inspected, report deterministic CI evidence as incomplete.
   - Do not claim a green result based on another commit SHA.
6. Inspect the changed-file list and relevant diffs. Determine the changed components and risks not covered by CI.
7. Run focused local verification only for uncovered risks, such as:
   - Docker executor behavior against a real locally provisioned image.
   - RuoYi runtime/API behavior against the read-only fixture.
   - Cross-process recovery, crash/restart, and durable-state reconciliation.
   - Complex concurrency/race probes and controlled fault injection.
   - Timing-sensitive or externally dependent end-to-end behavior.
   - Exploratory checks requiring independent observation.
8. Do not repeat the full pytest suite by default. Repeat deterministic tests only when CI is unavailable/stale, a local discrepancy needs diagnosis, or the project owner explicitly requests it. Clearly label any repeated run as supplementary.
9. Run `bash scripts/verification/postflight.sh` when available and safe:
   - Confirm HEAD did not change and the worktree remains clean.
   - Do not clean or revert unexpected changes. Report them.
10. Produce the required report below.

## Required final report

Report:
- Result: PASSED / FAILED / BLOCKED (or partially passed only when clearly scoped).
- Target commit SHA.
- GitHub Actions run URL, workflow, conclusion, actual test counts, and skipped checks.
- Changed files and impact assessment.
- Exact local commands, environment, and why each was needed.
- Complex/non-deterministic scenarios executed and observed results.
- Failures with reproduction evidence and relevant log paths.
- Temporary artifact locations.
- Worktree status after validation.
- Tests not run, skipped, blocked, or unavailable and why.

Never say the acceptance passed if any required check was skipped, failed, blocked, or unavailable. A successful deterministic CI run is necessary evidence, but it does not replace local checks required for uncovered complex risks.

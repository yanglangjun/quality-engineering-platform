# Verification Rules

## Mandatory layered testing policy

Follow the repository-wide policy in `AGENTS.md`, the operational skill `.claude/skills/testing-strategy/SKILL.md`, and the canonical strategy in `docs/development/VERIFICATION_STRATEGY.md`.

**GitHub Actions is the default execution environment for deterministic tests. Local Claude Code is reserved for complex, non-deterministic, real-environment, or independently observed checks that CI does not reliably cover.**

- Deterministic unit, integration, regression, static, lint, type, syntax, and compile checks belong in CI whenever they can run reliably there.
- Do not leave deterministic tests local-only merely because CI configuration needs work.
- Local runtime dependency alone does not imply non-determinism. If the environment can be provisioned reproducibly in CI, automate it there.
- Local Claude verification should target uncovered risks such as real Docker/RuoYi runtime behavior, cross-process recovery, crash/restart, complex race probes, fault injection, and exploratory acceptance.
- Convert stable discoveries from local exploratory checks into deterministic CI regression tests where practical.

## CI result is the deterministic quality gate

For each pushed commit:
1. Identify the GitHub Actions run for the exact commit SHA.
2. Inspect the workflow conclusion, jobs, steps, test counts, failures, and skips.
3. Do not treat missing, stale, failed, cancelled, blocked, or skipped required checks as passed.
4. A green run proves only the checks that the workflow actually executed.
5. Do not weaken assertions or hide failures to obtain a green workflow.

The current Python workflow runs the complete default pytest suite. Its existing opt-in Docker and RuoYi tests may be skipped when their environment prerequisites are absent; those skips must be reported honestly and do not prove runtime integration passed.

## Local Claude verification and /verify-commit

Use `/verify-commit <target-sha>` for a complete vertical product slice, high-risk architecture/security/persistence/concurrency/authorization/execution change, or explicit stage acceptance.

The local acceptance workflow must:
- Confirm the exact target SHA and clean worktree.
- Inspect the GitHub Actions result for that exact SHA.
- Review changed files and identify risks not covered by CI.
- Run only focused complex/non-deterministic or real-environment checks needed for those uncovered risks.
- Avoid rerunning the full deterministic pytest suite by default when CI already passed for the exact SHA.
- Report all commands, evidence, skips, blocks, and limitations.

If CI cannot be inspected, say so. Do not invent a result or silently substitute a different SHA. Claude Code is verification-only and must not fix defects or modify maintained assets.

## Role and file permissions

Claude Code performs verification only, not development. It must not modify maintained platform project assets or any maintained file in the RuoYi system under test.

**Disposable verification artifacts are allowed.** Claude Code may create, update, and delete temporary files that exist solely as test/runtime outputs, including logs, caches, coverage data, generated reports, temporary test data, and similar intermediate artifacts. These files must not be source code, tests, configuration, documentation, dependency declarations, scripts, fixtures, or other maintained project assets, and must never be staged or committed.

Prefer temporary directories outside the repository. If outputs must be created inside the repository, use established Git-ignored output/cache directories. Git-ignored or untracked status alone does not make a maintained project file disposable.

Do not use this allowance to update snapshots, fixtures, source files, configuration, or documentation. Do not run auto-fix, generators, or migrations against maintained project assets. If uncertain about a file's status, stop and ask the project owner.

## RuoYi functional validation

Treat `.workspace/ruoyi` as immutable project input. Do not edit its source, configuration, scripts, database files, or build files. Service startup and API requests are allowed when they do not alter maintained project assets. Disposable logs, caches, runtime outputs, and temporary test data are allowed, preferably outside the fixture directory. Any required database initialization must use an already prepared disposable environment; do not modify the fixture to make validation possible.

## Reporting

Report actual results only. Include target commit SHA, CI run and conclusion, worktree status before and after, exact commands, pass/fail/skip counts where available, relevant API/response/log evidence, temporary artifact locations, and limitations. Never claim a test ran if it did not.

Distinguish a successful deterministic CI run from a passed independent acceptance. Any required local profile that was skipped, failed, or blocked prevents an overall PASSED result.

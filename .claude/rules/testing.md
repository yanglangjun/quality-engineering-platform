# Verification Rules

## Role and file permissions

Claude Code performs verification only, not development. It must not modify maintained platform project assets or any maintained file in the RuoYi system under test.

**Disposable verification artifacts are allowed.** Claude Code may create, update, and delete temporary files that exist solely as test/runtime outputs, including logs, caches, coverage data, generated reports, temporary test data, and similar intermediate artifacts. These files must not be source code, tests, configuration, documentation, dependency declarations, scripts, fixtures, or other maintained project assets, and must never be staged or committed.

Prefer temporary directories outside the repository. If outputs must be created inside the repository, use established Git-ignored output/cache directories. Git-ignored or untracked status alone does not make a maintained project file disposable.

Do not use this allowance to update snapshots, fixtures, source files, configuration, or documentation. Do not run auto-fix, generators, or migrations against maintained project assets. If uncertain about a file's status, stop and ask the project owner.

## Verification levels and development cadence

Use the repository verification strategy in \`docs/development/VERIFICATION_STRATEGY.md\` as the source of truth.

- **L1 quick check:** run \`bash scripts/verification/quick-check.sh\` for every code commit. It performs whitespace checks, changed-shell syntax checks, changed-Python compilation, and focused tests for changed test files. It is not a full regression suite.
- **L2 integration profile:** run \`bash scripts/verification/run-integration.sh <profile>\` at the end of a related development batch or when the risk matrix requires it. Supported profiles are \`backend-core\`, \`docker-executor\`, and \`ruoyi-runtime\`. A profile with missing prerequisites must be reported as blocked, not passed.
- **L3 independent acceptance:** run \`/verify-commit <target-sha>\` for a complete vertical product slice, a high-risk architectural/security/persistence/execution change, or an explicitly requested stage acceptance. Do not invoke L3 for every low-risk commit by default.
- Do not skip a required level because an earlier level passed. L1/L2 results and L3 reports must identify the exact target commit SHA.
- Group related low-risk edits into a coherent batch. Do not stop development for non-blocking observations; record them for a relevant follow-up batch. Stop for correctness, security, data-integrity, or execution-isolation blockers.

## Test sequence for L3 acceptance

1. Check \`git status --short\`; stop if there are local changes before pulling.
2. Pull using fast-forward only.
3. Record \`git rev-parse HEAD\`.
4. Run focused existing tests where applicable.
5. Run the full relevant test suite.
6. Run functional validation against the RuoYi fixture where applicable and required by the change.
7. Record exact commands and outcomes.
8. After validation, inspect \`git status --short\`; identify temporary artifacts and unexpected maintained-file changes. Do not stage, commit, clean, or revert anything.

For the Python package, the full test command is \`python -m pytest -v\` from \`backend/quality-engine/\`. Prefer the interpreter at \`backend/quality-engine/.venv/bin/python\`, then the repository-root \`.venv/bin/python\`, then a system \`python3\` with pytest installed.

To prepare a local backend environment when needed:

\`\`\`bash
cd backend/quality-engine
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
\`\`\`

Do not alter project dependency declarations merely to repair a local environment. The standard L3 runner must diagnose a missing pytest installation and print these setup instructions; it must not silently install dependencies.

## RuoYi functional validation

Treat \`.workspace/ruoyi\` as immutable project input. Do not edit its source, configuration, scripts, database files, or build files. Service startup and API requests are allowed when they do not alter maintained project assets. Disposable logs, caches, runtime outputs, and temporary test data are allowed, preferably outside the fixture directory. Any required database initialization must use an already prepared disposable environment; do not modify the fixture to make validation possible.

## Reporting

Report actual results only. Include target commit SHA, worktree status before and after, command, pass/fail/skip count, API endpoint counts when relevant, relevant response/log excerpts, temporary artifact locations, and limitations. Never claim a test ran if it did not.

Distinguish a passed test suite from a passed acceptance: any required profile that was skipped, failed, or blocked prevents an overall PASSED result.

# Verification Rules

## Role and file permissions

Claude Code performs verification only, not development. It must not modify maintained platform project assets or any maintained file in the RuoYi system under test.

**Disposable verification artifacts are allowed.** Claude Code may create, update, and delete temporary files that exist solely as test/runtime outputs, including logs, caches, coverage data, generated reports, temporary test data, and similar intermediate artifacts. These files must not be source code, tests, configuration, documentation, dependency declarations, scripts, fixtures, or other maintained project assets, and must never be staged or committed.

Prefer temporary directories outside the repository. If outputs must be created inside the repository, use established Git-ignored output/cache directories. Git-ignored or untracked status alone does not make a maintained project file disposable.

Do not use this allowance to update snapshots, fixtures, source files, configuration, or documentation. Do not run auto-fix, generators, or migrations against maintained project assets. If uncertain about a file's status, stop and ask the project owner.

## Test sequence

1. Check `git status --short`; stop if there are local changes before pulling.
2. Pull using fast-forward only.
3. Record `git rev-parse HEAD`.
4. Run focused existing tests.
5. Run the full relevant test suite.
6. Run functional validation against the RuoYi fixture where applicable.
7. Record exact commands and outcomes.
8. After validation, inspect `git status --short`; identify temporary artifacts and unexpected maintained-file changes. Do not stage, commit, clean, or revert anything.

For the Python package, the usual test command is `python -m pytest -v` from `backend/quality-engine/`. Use an existing virtual environment if available. Do not alter project dependency declarations.

## RuoYi functional validation

Treat `.workspace/ruoyi` as immutable project input. Do not edit its source, configuration, scripts, database files, or build files. Service startup and API requests are allowed when they do not alter maintained project assets. Disposable logs, caches, runtime outputs, and temporary test data are allowed, preferably outside the fixture directory. Any required database initialization must use an already prepared disposable environment; do not modify the fixture to make validation possible.

## Reporting

Report actual results only. Include commit SHA, worktree status before and after, command, pass/fail/skip count, API endpoint counts, relevant response/log excerpts, temporary artifact locations, and limitations. Never claim a test ran if it did not.

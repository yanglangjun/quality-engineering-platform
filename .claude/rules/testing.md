# Verification Rules

## Read-only guarantee

Claude Code performs verification only. It must not write to the platform repository or the RuoYi system under test. Do not use file-editing tools, auto-fix options, generators, migrations, or shell scripts that write into either project.

If a test or tool attempts to update snapshots, fixtures, source files, configuration, or documentation, stop that operation and report it. Prefer temporary output directories outside the repository for logs and generated reports.

## Test sequence

1. Check `git status --short`; stop if there are local changes.
2. Pull using fast-forward only.
3. Record `git rev-parse HEAD`.
4. Run focused existing tests.
5. Run the full relevant test suite.
6. Run functional validation against the RuoYi fixture where applicable.
7. Record exact commands and outcomes.

For the Python package, the usual test command is `python -m pytest -v` from `api-discovery/`. Use an existing virtual environment if available. Do not alter project dependency declarations.

## RuoYi functional validation

Treat `.workspace/ruoyi` as immutable test input. Do not edit its source, configuration, scripts, database files, or build files. Service startup and API requests are allowed when they do not alter project files. Any required database initialization must use an already prepared disposable environment; do not modify the fixture to make validation possible.

## Reporting

Report actual results only. Include commit SHA, command, pass/fail/skip count, API endpoint counts, relevant response/log excerpts, and limitations. Never claim a test ran if it did not.

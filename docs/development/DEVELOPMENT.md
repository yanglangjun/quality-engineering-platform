# Development Guide

## Product authority

[PRODUCT_SPECIFICATION.md](../PRODUCT_SPECIFICATION.md) is the normative product and domain contract. The PRD, architecture, database schema, API, frontend, task protocol, execution engine, and tests must conform to it.

## Collaboration workflow

- ChatGPT web: product analysis, architecture, implementation, documentation, and direct commits to `main`.
- Claude Code: independent, read-only acceptance and test execution for the exact requested commit; it does not modify or commit source code.
- GitHub Actions: deterministic, repeatable automated checks.
- User: final decision maker.

The repository uses a single `main` branch. Do not create branches or pull requests unless the user explicitly changes this rule.

## Implementation rules

1. Define domain behavior before changing persistence, APIs, or UI.
2. Keep task identity bound to project, requirement snapshot, base SHA, target SHA, and Diff digest.
3. Keep business data in PostgreSQL. Filesystem artifacts are transport or large-object storage, not a parallel business database.
4. Use versioned schemas for task, event, evidence, and report contracts.
5. Add tests for state transitions, immutable snapshots, digests, idempotency, failure recovery, and authorization.
6. Keep qe-monitor an internal implementation of QEP's execution contract; do not create separate product semantics there.
7. Do not introduce model clients, general Agent Runtime, chat UI, or autonomous product policy into QEP.
8. Bash commands provided to the user must be single-line commands.
9. Claude acceptance instructions should be one concise copyable block and normally invoke `/verify-commit <full SHA>`.

## Verification

GitHub Actions runs deterministic tests and static checks. Claude Code performs independent checks that require repository understanding, realistic local execution, or human-style judgment. Reports must identify the exact commit SHA and distinguish execution status from test verdict.

## Database changes

- Add an Alembic migration for every schema change.
- Test PostgreSQL constraints, JSONB behavior, transactions, concurrency, and migration upgrades.
- Do not use SQLite as a substitute for PostgreSQL integration semantics.
- Avoid destructive database operations on stable environments.

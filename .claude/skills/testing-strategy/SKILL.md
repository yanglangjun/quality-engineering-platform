---
name: testing-strategy
description: Apply the repository-wide CI-first layered testing policy when planning, adding, running, or reporting tests and verification.
---

# Testing Strategy — Layered Verification

This skill operationalizes the mandatory policy in the root `AGENTS.md`. Follow it whenever planning test coverage, changing CI, deciding who runs a test, or preparing an independent acceptance.

## Core rule

**GitHub Actions runs deterministic tests. Local Claude Code runs only the complex, non-deterministic, or real-environment verification that CI does not reliably cover.**

Do not confuse test complexity with test location: a complex but repeatable test that runs reliably in CI still belongs in CI. Do not classify a test as non-deterministic merely because it needs Docker or another service; first assess whether that environment can be provisioned reproducibly in CI.

## 1. Classification

### CI / GitHub Actions

Default destination for:
- Unit and component tests.
- Deterministic integration tests.
- Regression tests with stable fixtures and assertions.
- Static analysis, lint, type checks, syntax checks, and compilation.
- Reproducible security and boundary tests that can run in the hosted runner.
- Any new test that can be made reliable and repeatable in CI.

When adding a deterministic test, ensure the workflow actually discovers and executes it. Do not rely on a local-only command as the permanent quality gate.

### Local Claude Code

Use for:
- Real runtime validation that requires a locally provisioned service, container, or fixture unavailable to CI.
- Cross-process, crash/restart, and recovery scenarios requiring stateful orchestration.
- Complex race/concurrency probes needing repeated runs or diagnostic observation.
- Exploratory end-to-end checks and behavior requiring human judgment.
- Non-deterministic integration with external systems or timing-sensitive runtime behavior.
- Independent stage acceptance of high-risk persistence, security, authorization, or execution-isolation changes.

Prefer converting stable findings from local exploratory testing into deterministic regression tests in CI.

## 2. Per-commit workflow

1. Push the coherent change to `main`; the GitHub Actions workflow runs automatically.
2. Identify the run for the exact target SHA. Never reuse a result from another SHA.
3. Inspect workflow conclusion, job steps, test counts, failures, and skips.
4. If CI fails, fix the issue and wait for a successful run on the new SHA before declaring deterministic verification complete.
5. If the change has a complex/non-deterministic risk, prepare a focused local Claude verification request describing only that uncovered scope.
6. Do not repeat the entire deterministic pytest suite locally by default when the exact SHA already has a successful CI run. Repeat it only if CI is unavailable/stale, local conditions expose a relevant discrepancy, or the project owner explicitly requests it.

## 3. Stage acceptance with /verify-commit

Use `/verify-commit <target-sha>` for a complete vertical slice, high-risk change, or explicitly requested stage acceptance.

The acceptance must:
- Confirm the exact target SHA and clean worktree.
- Inspect the GitHub Actions run for that exact SHA and report its actual result.
- Treat failed, missing, stale, cancelled, or skipped required CI checks as incomplete.
- Inspect the changed files and identify risks not covered by CI.
- Run focused local checks only for those uncovered complex/non-deterministic risks.
- Report commands, environment, observations, reproduction evidence, skips, blocks, and limitations.
- Remain strictly read-only with respect to maintained project assets.

Do not rerun the full deterministic suite by default. The purpose of local acceptance is to add independent evidence, not duplicate CI. If the GitHub run cannot be inspected from the local environment, report that limitation explicitly; do not invent a CI result.

## 4. Outcome semantics

- **PASS:** the check actually ran and all required assertions passed.
- **FAIL:** the check ran and a test/assertion failed.
- **BLOCKED:** a required dependency, image, service, fixture, permission, or tool was unavailable.
- **SKIPPED:** the test runner intentionally did not execute the check.

A skipped or blocked check never counts as passed when that check is required for acceptance. A successful CI run is not proof of behavior outside its declared workflow scope.

## 5. Reporting format

For each verification layer, report:
- Target commit SHA.
- CI workflow/run URL and conclusion, when applicable.
- Exact command or workflow/job.
- Environment and prerequisites.
- Passed/failed/skipped counts when available.
- Local complex scenarios executed and their observed outcomes.
- Defects with reproduction steps and evidence.
- Checks not run, blocked, or skipped, with reasons.

Never present a combined “all passed” result when any required layer is missing, failed, blocked, or skipped.

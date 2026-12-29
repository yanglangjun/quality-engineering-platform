# Repository Engineering Rules

These rules apply to every AI agent and contributor working in this repository. They are mandatory unless the project owner explicitly changes them.

## 1. Role boundaries

- ChatGPT is the implementation agent: it designs, edits, tests, and commits project changes.
- Local Claude Code is an independent verification agent only. It may inspect, execute tests, collect evidence, and report findings.
- Claude Code must not modify maintained project assets, fix defects, stage, commit, or push. Follow `CLAUDE.md` and `.claude/rules/testing.md` for the complete boundary.
- Use `main` as the shared development branch. Do not create or switch branches unless the project owner explicitly authorizes it.

## 2. Mandatory layered testing policy

The repository uses **CI-first deterministic testing and local risk-based independent verification**.

### GitHub Actions owns deterministic tests

Tests that are repeatable, have stable assertions, and can run in the hosted CI environment belong in GitHub Actions by default. This includes:

- Unit tests.
- Deterministic integration tests.
- Regression tests.
- Static checks, linting, type checks, and syntax/compile checks when configured.
- Any newly added test that can run reliably in CI.

Do not move a deterministic test to local Claude Code merely because it is inconvenient to maintain in CI. If a deterministic test is currently missing from CI, prefer extending the workflow so it runs there.

### Local Claude Code owns complex/non-deterministic verification

Use local Claude Code for checks that genuinely need local or real runtime conditions, complex orchestration, non-deterministic behavior, or independent observation, for example:

- Real Docker/runtime integration that depends on locally provisioned images or services not available in CI.
- Cross-process behavior, crash/restart recovery, and controlled fault injection requiring a stateful environment.
- Complex concurrency/race probes whose outcomes require repeated observation and diagnosis.
- End-to-end behavior involving a real RuoYi fixture or external runtime.
- Exploratory checks and acceptance judgments that cannot yet be expressed as stable automated assertions.

Environment dependence alone does not make a test non-deterministic. If a real-environment test can be made repeatable and supported in CI, it should be automated there.

### Execution sequence

1. Every pushed commit is checked by the GitHub Actions workflow for the exact commit SHA.
2. Read the CI result before treating deterministic verification as complete.
3. Run local Claude verification only for the complex/non-deterministic checks required by the change risk or stage acceptance.
4. For important stages and high-risk changes, invoke `/verify-commit <target-sha>`; its focus is the CI evidence plus the uncovered local verification scope, not redundant execution of the entire deterministic suite.
5. If CI is missing, stale, failed, or did not cover the changed deterministic behavior, do not claim that layer passed. Repair CI coverage or run a clearly labeled temporary diagnostic while preserving the gap.
6. If local verification finds a defect, report evidence to ChatGPT. Claude Code must not fix it.

## 3. Result integrity

- `PASS`, `FAIL`, `BLOCKED`, and `SKIPPED` are distinct outcomes.
- A skipped or blocked test is never a pass.
- Never weaken assertions, hide failures, or skip tests merely to obtain a green workflow.
- Every result must identify the exact commit SHA, command/workflow, environment, and actual counts where available.
- Do not claim a check ran if it did not.
- A green CI run proves only the checks actually executed by that workflow; it does not prove real-runtime behavior that CI did not exercise.

## 4. Development cadence

- Group related implementation work into coherent batches and keep development moving.
- Do not request a full local Claude audit after every low-risk edit or commit.
- Use CI as the continuous feedback loop; use local Claude verification at meaningful risk/stage boundaries.
- Stop for correctness, security, data-integrity, authorization, or execution-isolation blockers. Record non-blocking observations for a relevant follow-up batch.

## 5. Required reading

Before changing or verifying the project, read:
- `PROJECT_CONTEXT.md` for durable project intent, architecture map, current work, decisions, and collaboration conventions.
- `CLAUDE.md` for Claude Code's role and safety boundary.
- `.claude/rules/testing.md` for detailed verification rules.
- `.claude/skills/testing-strategy/SKILL.md` for test classification and execution policy.
- `docs/development/VERIFICATION_STRATEGY.md` for the canonical verification strategy.

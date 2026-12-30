# Development Verification Strategy

**Status:** Active engineering policy

## 1. Purpose

The platform uses AI-assisted development. Verification must provide trustworthy evidence without making repeated local full-suite execution an unnecessary bottleneck.

The operating principle is:

**CI-first deterministic testing, local risk-based independent verification.**

GitHub Actions is the default execution environment for deterministic tests. Local Claude Code is reserved for complex, non-deterministic, real-environment, or independently observed verification that CI does not reliably cover.

## 2. Test ownership and classification

### GitHub Actions — deterministic quality gate

Tests belong in CI when they are repeatable, have stable assertions, and can run reliably in the hosted workflow. This includes:

- Unit and component tests.
- Deterministic integration tests.
- Regression tests using stable fixtures and controlled dependencies.
- Static analysis, lint, type, syntax, and compilation checks when configured.
- Reproducible security and boundary tests.
- Any new test that can reliably run in CI.

Do not keep deterministic tests local-only because CI configuration is inconvenient. When a deterministic test is missing from the workflow, prefer extending CI coverage.

### Local Claude Code — complex/non-deterministic verification

Use local Claude Code when verification genuinely requires complex orchestration, local or real runtime conditions, non-deterministic behavior, or independent human observation. Examples:

- Real Docker or service integration depending on locally provisioned images/services unavailable to the hosted runner.
- Cross-process behavior, crash/restart recovery, and stateful fault injection.
- Complex concurrency/race probes requiring repeated observation and diagnosis.
- End-to-end behavior against a real RuoYi fixture or external runtime.
- Exploratory checks and acceptance judgments that cannot yet be expressed as stable automated assertions.
- Independent stage acceptance for high-risk persistence, security, authorization, or execution-isolation changes.

Environment dependence alone does not make a test non-deterministic. If a real-environment test can be provisioned reproducibly and run reliably in CI, it should be automated there. Stable findings from local exploratory checks should be converted into deterministic CI regression tests where practical.

## 3. Per-commit workflow

1. Commit and push the coherent change to `main`; the GitHub Actions workflow runs automatically.
2. Identify the workflow run for the exact target commit SHA.
3. Inspect conclusion, jobs, steps, test counts, failures, and skips.
4. If CI fails, fix the issue and wait for a successful run on the new SHA before declaring deterministic verification complete.
5. If the change has complex/non-deterministic risks, prepare a focused local Claude verification request covering only the uncovered scope.
6. Do not repeat the entire deterministic pytest suite locally by default when the exact SHA has a successful CI run. Repeat only when CI is unavailable/stale, a local discrepancy needs diagnosis, or the project owner explicitly requests it.

## 4. Independent acceptance with /verify-commit

Run `/verify-commit <target-sha>` for:

- A complete vertical product slice.
- Material architecture or repository-boundary changes.
- Persistence, concurrency, authorization, security, or execution-isolation changes.
- Changes to verification orchestration or quality-result interpretation where failure could invalidate platform trust.
- Explicit stage acceptance.

The local read-only acceptance must:
1. Confirm the exact target SHA and clean worktree.
2. Inspect the GitHub Actions run for that exact SHA.
3. Review changed files and identify risks not covered by CI.
4. Run focused local checks only for uncovered complex/non-deterministic or real-environment risks.
5. Report actual evidence, commands, environment, skips, blocks, and limitations.
6. Never modify maintained project assets, fix defects, stage, commit, or push.

Do not rerun the full deterministic suite by default. Local acceptance supplements CI rather than duplicating it. If the CI result cannot be inspected, report that limitation explicitly; do not invent a result or silently substitute another SHA.

## 5. Risk trigger matrix

| Change type | Deterministic CI | Local Claude verification |
|---|---|---|
| Documentation-only change | Workflow's standard checks | Normally not required |
| Unit/regression test addition | Required | Only if uncovered complex runtime risk remains |
| Backend source or packaging change | Required | At batch/stage boundary when risk requires real runtime checks |
| API contract or cross-module behavior | Required | Complex end-to-end behavior not covered by CI |
| Docker executor / RuoYi runtime | All reproducible checks | Real local runtime checks if CI cannot provision the environment |
| Persistence, concurrency, permissions, security, isolation | Required | Required for complex/stateful risks not reliably exercised in CI |
| Complete vertical product slice | Required | Independent acceptance |

When a batch contains multiple change types, use the highest applicable local verification requirement. Do not repeat expensive checks after every small edit; run them at the coherent batch or stage boundary against the exact final SHA.

## 6. Result semantics

- **PASS:** the requested command/workflow actually ran and all its assertions passed.
- **FAIL:** the check ran and reported a failing assertion, test, syntax check, or validation.
- **BLOCKED:** the check could not run because a required tool, dependency, image, fixture, service, or permission was unavailable.
- **SKIPPED:** a test runner intentionally did not execute an opt-in test.

A skipped or blocked check is not a pass when that check is required. A green CI run proves only the checks actually executed by that workflow; it does not prove real-runtime behavior that CI did not exercise. Tie every result to the exact SHA, command/workflow, environment, and profile.

## 7. Independence and AI-generated work

AI may implement code, propose tests, analyze failures, and draft fixes. The same AI-generated change and its self-authored tests are not sufficient as the sole evidence of correctness.

Use independent evidence appropriate to the risk: deterministic CI tests, known-behavior references, real integration targets, controlled defect probes, and independent local acceptance. Preserve the distinction between confirmed facts, hypotheses, test outcomes, and unresolved risks.

## 8. Current scope and evolution

The current GitHub Actions workflow runs the complete default Python pytest suite. Its opt-in Docker and RuoYi tests may be skipped when prerequisites are absent; those skips must remain visible and must not be represented as successful runtime validation.

Extend CI as additional deterministic checks become available. Keep complex local verification for risks CI cannot reliably cover. Do not publish a CI check as covered until the workflow actually executes it and its result is observable.

## 8. Defect-to-regression learning loop

Every material defect discovered during development or customer-project validation should be evaluated for durable regression coverage. This is a required engineering practice and a future platform capability.

### 8.1 Intake and evidence

Record the defect source (Claude Code, human, customer, CI, or automated check), affected platform/customer project and revision, environment, observed and expected behavior, reproduction conditions, root-cause confidence, fix reference, and original evidence (logs, traces, reports, inputs, screenshots, artifacts). Keep confirmed facts separate from hypotheses. A narrative report alone is not execution evidence.

### 8.2 Conversion and promotion

Use the lifecycle: Discovered → Recorded → Triaged/Analyzed → Regression Designed → Implemented → Validated → Promoted → Maintained/Retired. AI can propose classification, root cause, reproduction, and test design, but proposals require review. A regression must demonstrate sensitivity to the original defect (pre-fix revision, controlled fault injection, minimized reproducer, or equivalent evidence), pass after the fix, have a reliable oracle and isolated prerequisites, and link to the defect and execution evidence before promotion. If these conditions cannot be met, retain it as assisted/manual coverage or mark it blocked; never misreport it as automated protection.

### 8.3 Execution boundary

- Defects in this platform's own code should produce repository regression tests and run in GitHub Actions when deterministic and provisionable.
- Defects in external customer projects should produce regression assets owned by that customer project and execute in the authorized isolated local Docker/runtime environment. Customer build/start/test execution is not a default GitHub Actions responsibility.
- When a customer defect exposes a shared platform-engine bug, create a sanitized synthetic reproducer or fixture for platform CI where possible. Preserve original customer evidence under its access controls; do not move customer source, secrets, or private data into CI for convenience.
- Keep non-deterministic/external operational scenarios explicitly classified as manual/assisted until trustworthy automation exists.

### 8.4 Architecture ownership

Defect management owns defect identity, lifecycle, triage, evidence provenance, and traceability. P4 continues to own reusable test intent (TestScenario/TestCase); P5 continues to own execution, actual outcomes, reports, and artifacts. The future design must link these records rather than duplicate them. AI-generated content is a proposal; promotion requires review and validated execution evidence.

### 8.5 Expected effect on local Claude verification

Local Claude Code remains useful for independent exploration and complex uncovered checks. Each material finding should be assessed for conversion into a deterministic regression at the correct ownership/execution layer. Over time, stable platform findings migrate into GitHub Actions, while customer-specific findings become reusable customer-project regression assets executed locally. This reduces repeated manual verification without erasing the customer/runtime boundary.

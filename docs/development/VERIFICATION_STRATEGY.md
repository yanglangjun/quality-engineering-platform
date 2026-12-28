# Development Verification Strategy

**Status:** Active development policy

## 1. Purpose

The platform is developed with substantial AI assistance. Verification must preserve trustworthy evidence without making a full independent audit the bottleneck for every small change.

The operating principle is:

**Continuous development, layered verification, risk-based independent acceptance.**

L1 and L2 are engineering feedback loops. L3 is an independent acceptance boundary. A lower level never substitutes for a higher level when the risk policy requires it.

## 2. Verification levels

### L1 — Quick check (every code commit)

Run:

\`\`\`bash
bash scripts/verification/quick-check.sh
\`\`\`

The script checks the committed diff (by default, \`HEAD^\` to \`HEAD\`) and any staged/unstaged changes:

- Git whitespace/error checks.
- Bash syntax for changed shell scripts.
- Python bytecode compilation for changed Python files.
- Focused pytest execution for changed Python test files, when pytest is installed.
- Explicitly reports when backend source or packaging changes require the L2 \`backend-core\` profile.

L1 is deliberately fast and scoped. It does not claim full regression coverage. It does not install dependencies, start Docker, start RuoYi, or run a full suite for every source edit.

Pass L1 before treating a code commit as ready for the next development task. If the script reports an L2 requirement, complete that profile before closing the related development batch.

### L2 — Integration and regression profiles (batch boundary / risk-triggered)

Run one or more profiles with:

\`\`\`bash
bash scripts/verification/run-integration.sh <profile>
\`\`\`

Supported profiles:

| Profile | Coverage | Prerequisites |
|---|---|---|
| \`backend-core\` | Complete default quality-engine pytest suite | Python environment with project dev dependencies |
| \`docker-executor\` | Opt-in real Docker executor security, workspace, timeout and cleanup probes | Docker CLI and prebuilt local image in \`QE_DOCKER_INTEGRATION_IMAGE\` |
| \`ruoyi-runtime\` | Real RuoYi runtime verification through DockerExecutor | Running RuoYi container, Docker CLI, and prebuilt local runner image |

Examples:

\`\`\`bash
bash scripts/verification/run-integration.sh backend-core
QE_DOCKER_INTEGRATION_IMAGE=<local-image> bash scripts/verification/run-integration.sh docker-executor
QE_P534_RUOYI_CONTAINER=<container> QE_P534_RUOYI_REVISION=<fixture-sha> QE_P534_RUNNER_IMAGE=qe-verification-runner:local bash scripts/verification/run-integration.sh ruoyi-runtime
\`\`\`

The integration runner never pulls images. Missing prerequisites produce a blocked result and a non-zero exit; they must not be reported as a pass. The RuoYi fixture remains read-only.

The existing full test runner, \`bash scripts/verification/run-tests.sh\`, remains the standard full-suite command used by L3. It requires a Python interpreter with pytest installed. To prepare the backend environment:

\`\`\`bash
cd backend/quality-engine
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
\`\`\`

The runner diagnoses missing pytest and prints these instructions. It does not install packages or silently alter the developer environment.

### L3 — Independent acceptance (stage / vertical slice / high risk)

Run:

\`\`\`text
/verify-commit <target-sha>
\`\`\`

L3 uses the read-only Claude Code verification workflow: clean-worktree preflight, fast-forward-only pull, exact SHA confirmation, full default pytest suite, component-specific checks, postflight, and a structured report.

L3 is required for:

- A complete frontend-plus-backend product slice.
- Material architecture or repository-boundary changes.
- Persistence, concurrency, authorization, security, or execution-isolation changes.
- Changes to verification orchestration or quality-result interpretation where failure could invalidate platform trust.
- Explicit stage acceptance.

L3 is not required for every low-risk documentation edit, isolated test addition, or routine local fix when the risk policy does not call for it. Those changes still require L1 and any relevant L2 profile.

## 3. Risk trigger matrix

| Change type | Minimum verification |
|---|---|
| Documentation-only change | L1 |
| Local shell/script change | L1; relevant L2 if execution behavior changes |
| Isolated test change | L1 focused tests |
| Backend source or packaging change | L1 + L2 \`backend-core\` before closing the batch |
| API contract or cross-module behavior | L1 + relevant L2; L3 when it changes a product acceptance boundary |
| Docker executor, RuoYi runtime, or CI integration | L1 + relevant Docker/RuoYi L2; L3 for material execution/security changes |
| Persistence, concurrency, permissions, security, isolation | L1 + L2 + L3 |
| Complete vertical product slice | L1 + relevant L2 + L3 |

When a batch contains multiple change types, use the highest applicable minimum. Do not run the same expensive profile repeatedly for each small commit in one coherent batch; run it at the batch boundary against the exact final batch SHA.

## 4. Development batch workflow

1. Group related tasks into a coherent batch with a clear scope.
2. Implement continuously; do not pause for a full Claude audit after each low-risk edit.
3. Commit changes to \`main\` using the repository's current Git workflow.
4. Run L1 for each code commit.
5. Run the required L2 profiles once the related batch is complete, unless a high-risk change requires an earlier check.
6. Request L3 only at the defined acceptance boundary.
7. Fix blocking failures, rerun the affected lower-level checks, and repeat L3 when the final target SHA changes.
8. Record non-blocking observations as follow-up work rather than interrupting unrelated development.

A test result is tied to the exact commit SHA, command, environment, and profile. If the SHA changes after a result was produced, that result does not automatically validate the new SHA.

## 5. Result semantics

- **PASS:** the requested command actually ran and all its assertions passed.
- **FAIL:** the command ran and reported a failing assertion, test, syntax check, or validation.
- **BLOCKED:** the command could not run because a required tool, dependency, image, fixture, or service was unavailable.
- **SKIPPED:** a test runner intentionally did not execute an opt-in test. A skip is not a pass for an acceptance that requires that test.

Never turn BLOCKED or SKIPPED into PASS by relying on a different test command. A manually created environment can provide useful diagnostic evidence, but it does not retroactively make the standard verification command pass.

## 6. Independence and AI-generated work

AI may implement code, propose tests, analyze failures, and draft fixes. The same AI-generated change and its self-authored tests are not sufficient as the sole evidence of correctness.

Use independent evidence appropriate to the risk: deterministic tests, known-behavior references, real integration targets, controlled defect probes, CI, and independent L3 review. Preserve the distinction between confirmed facts, hypotheses, test outcomes, and unresolved risks.

## 7. Scope and future extension

This policy initially covers the Python quality-engine and the existing Docker/RuoYi integration probes. Add frontend, API-contract, browser E2E, and other L2 profiles when those test commands and product workflows exist. Do not publish a profile as supported until its command, prerequisites, result semantics, and failure behavior are implemented and exercised.

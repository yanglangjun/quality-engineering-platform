# Project Context — Durable Handoff

**Purpose:** Preserve the project's current product intent, architecture, decisions, collaboration rules, and active work so a new ChatGPT conversation can resume without relying on prior chat history.

**Last reviewed:** 2027-01-01  
**Source of truth:** GitHub `main`; detailed specifications and source code take precedence over this summary.  
**Current implementation baseline:** consult the current `main` HEAD and its exact-SHA CI/acceptance evidence. `f5afe51463f1348b1f18831a702d6739c7bd9678` is the historical Original Stage 1 acceptance SHA, not the current implementation baseline. The persistence/documentation decision convergence was accepted at `b084b25ffd7a0bf8a325fb04e10d2c8bd7d47e06`.

> This document is a maintained handoff snapshot, not a substitute for reading the relevant specification, implementation, tests, and commit history. Update it when a major decision, stage, acceptance result, or next-step priority changes. Always replace stale SHA/status statements with evidence from the current repository.
>
> **Persistence decision update (2027-01-01):** The older stage and migration snapshots below are historical context, not active instructions. The repository owner adopted [ADR-004](docs/architecture/ADR-004-no-historical-data-migration.md): the redesigned system starts from an empty PostgreSQL business database; historical SQLite/JSON/JSONL records are not imported. [Persistence Architecture](docs/architecture/PERSISTENCE_ARCHITECTURE.md) and the integrated implementation roadmap are authoritative. Preserve validated business rules, but do not migrate historical records or clean existing databases/workspaces.

## 1. Product intent and boundaries

The accepted long-term product direction is **Autonomous Quality Engineering System**: a deterministic Quality Engineering System, a governed Quality Knowledge System, and an independently evaluating Quality Intelligence System, with Quality Experience as the evidence-backed bridge. This is a target direction; current implementation remains narrower.

- The platform owns and persists quality facts: projects/revisions, discovered quality assets, test assets, rules, execution history, structured results, reports, logs, and evidence.
- AI is an interchangeable capability used for analysis, test design, diagnosis, and explanation. AI output is not authoritative quality evidence and must not bypass platform validation, execution, parsing, or persistence.
- Formal quality conclusions must be grounded in actual execution, structured results, and durable logs/reports/evidence. An external Claude narrative or an AI-generated summary alone is not a platform result.
- Initial target system is Java Spring MVC / Spring Boot 3, with RuoYi SB3 as the first source/runtime fixture. Other language/framework adapters are future extension points.
- Keep scanner/discovery responsibilities separate from downstream test design, execution, AI diagnosis, and governance unless a later approved specification explicitly changes the boundary.

## 2. Architecture and capability map

The project has been developed in coherent capability increments. Use the detailed specifications as the contract; this section is an orientation map.

### Quality asset discovery

- Java Spring MVC API/controller scanner discovers route paths, HTTP methods, permissions, deprecation metadata, and source evidence.
- DTO/schema discovery is a separate increment: fields, types, inheritance, annotations, Bean Validation, Jackson serialization behavior, and evidence.
- Effective schema and API-to-schema relationship discovery follows DTO scanning.
- Versioning/diffing binds discovered assets to immutable project revisions, uses semantic fingerprints, preserves evidence, and analyzes direct/indirect contract impact.
- Main development plan: `docs/development/API_DISCOVERY_PLAN.md`.
- Detailed specifications include `JAVA_DTO_SCANNER_SPECIFICATION.md`, `D3_QUALITY_ASSET_VERSIONING_SPECIFICATION.md`, and related scanner plans.

### Test asset management

- P4 defines managed test assets separately from execution attempts.
- TestScenario/TestCase are design-time assets; execution outcomes must not be written back into these definitions.
- See `docs/development/P4_TEST_ASSET_MANAGEMENT_SPECIFICATION.md`.

### Verification execution and durable evidence

- P5.1 establishes the execution request/result and executor contract; LocalProcessExecutor is for trusted commands, not an untrusted-code sandbox.
- P5.2 adds Docker-based isolation for project-controlled workloads, with no-network-by-default behavior, bounded resources, controlled target access, and no fallback to host execution on Docker failure.
- P5.3 adds durable VerificationRun, ExecutionRecord, TestCaseResult, TestReport, and ArtifactRecord concepts, JUnit parsing/reconciliation, and RuoYi runtime verification.
- Relevant specifications: `P5_1_EXECUTION_FOUNDATION_SPECIFICATION.md`, `P5_2_DOCKER_EXECUTION_SPECIFICATION.md`, `P5_3_RUNTIME_VERIFICATION_SPECIFICATION.md`.
- Do not infer that a specification is fully implemented merely because it exists. Check its status, acceptance SHA, current code, and tests.

### Durable execution tasks / quarantine lifecycle

- Implemented durable task lifecycle, worker startup/rollback and reaper safety, read-only task APIs, regression execution workbench UI, quarantine of unverifiable P5 Run state, and fail-closed operator revalidation.
- Operator resolution now uses a durable prepare -> task commit -> append-only event protocol. The original `quarantine_reason` is retained as historical fact. Recovery reconstructs committed markers/events, leaves prepared-only intents pending, and re-quarantines integrity mismatches. Replay binds the resolution ID to the original task, operator, reason, and source version.
- Executor resource ownership is persisted in an append-only resource registry. LocalProcess records process-group identity. Docker records deterministic container/network names, managed/run/execution labels, Docker CLI configuration fingerprint, and prepared/started/absent/unknown lifecycle events.
- Docker recovery is read-only: it inspects both containers and internal networks, checks the recorded workspace/CLI/daemon identity, and fails closed for unknown state, malformed records, Docker daemon errors, or remaining resources. Unfinished launches require a quiet observation window to detect delayed resource creation.
- The operator resolution endpoint is now wired into the local web server:
  `POST /api/projects/{project_id}/quality-assets/test-assets/regression-plans/{plan_id}/execution-tasks/{task_id}/resolve`.
  The operator token is accepted only from `X-QE-Operator-Token`; server-side configuration owns the Docker recovery adapter and all storage roots. Runtime/task/ledger/verification stores are rejected if placed inside the mounted project workspace. A successful response includes the resolved task and its append-only audit event.
- Commit history for this slice: `860a978` (executor resource ownership), `6f66027` (registry durability/recovery corrections), `a925c96` (exact-run recovery probes), and `c52f455` (operator resolution API and daemon-context binding).
- CI at `c52f455e69e874d0bbbd82ba2db15f5d2355fb31`: **493 passed, 3 skipped, 0 failed** on GitHub Actions / Ubuntu / Python 3.11 (37.24 seconds). The three skips are opt-in Docker/RuoYi runtime tests whose prerequisites are not provisioned in hosted CI; they are not counted as passes.
- A deterministic HTTP integration test now exercises the real `DurableRegressionExecutionService` and JSON task repository through the operator endpoint. It seeds a quarantined task and terminal P5 Run, injects only the executor-absence probe, then verifies the persisted task transition and append-only audit event.
- Commit `c2ef45714082b0450ec5de50480aed4f42658995` CI run [52671971010](https://github.com/yanglangjun/quality-engineering-platform/actions/runs/52671971010): **494 passed, 3 skipped, 0 failed** (Ubuntu, Python 3.11; 36.75 seconds).
- Independent local Claude verification of `c2ef457` found two defects: (1) Docker daemon/socket/context failures containing broad phrases such as "no such" or "not found" could be misclassified as resource absence; (2) opt-in Docker integration test monkeypatches still accepted only one argument after `_container_name` gained the optional `run_id` parameter. The same report recorded PASS for the other real Docker ownership/recovery probes, crash recovery, and HTTP security probes.
- Commit `24ab1f4f0294952f579dd67eaf634278009d2a14` fixed those two findings with exact resource-specific error matching and compatible integration monkeypatch signatures. Its CI run [52675323950](https://github.com/yanglangjun/quality-engineering-platform/actions/runs/52675323950) reported **508 passed, 3 skipped, 0 failed** (Ubuntu, Python 3.11; 37.71 seconds).
- Focused independent re-verification of `24ab1f4` confirmed FAIL-1 and FAIL-2 were fixed, but discovered FAIL-3 using a real Docker 29.6.1 daemon: missing-resource inspect returns `stdout=[]` plus a resource-specific stderr diagnostic. The classifier concatenated both streams and rejected the legitimate response, breaking successful execution, recovery confirmation, and the cleanup quiet-window observation. A delayed-created probe container was observed and then manually cleaned by the verifier.
- The classifier now accepts only empty stdout or the exact empty JSON array `[]`, while requiring the stderr diagnostic to exactly identify the requested missing container/network. Socket/context/daemon errors, unexpected stdout, wrong resource names, and unknown diagnostics remain fail-closed. The existing cleanup quiet-window behavior is retained; regression tests cover the real CLI two-stream response, recovery quiet-window repetition, and a delayed container appearing during cleanup.
- GitHub Actions now provisions `python:3.11-slim` and runs `bash scripts/verification/run-integration.sh docker-executor` against a real Docker daemon before the complete pytest suite. This converts the stable Docker executor L2 integration checks from permanently skipped local-only coverage into a CI gate.
- Commit `9056832a50a9a2a5978495051281702a803a4bc2` CI run [52679673936](https://github.com/yanglangjun/quality-engineering-platform/actions/runs/52679673936): real Docker executor integration **2 passed, 0 failed** (6.33 seconds); complete pytest **515 passed, 3 skipped, 0 failed** (Ubuntu, Python 3.11; 38.55 seconds). The three skips in the default pytest invocation include the opt-in Docker tests (already executed and passed in the preceding dedicated L2 step) and the RuoYi runtime test, which remains unprovisioned.
- Intermediate CI attempts `52679267584` and `52679447872` failed on test-harness issues (missing stdout support in the helper, then an insufficient cleanup test time budget); both were corrected without weakening assertions. The final exact-SHA run above is green.
- Focused independent re-verification of `9056832` identified the real Docker inspect two-stream response issue (FAIL-3). The classifier fix was accepted at `9056832`; a subsequent diagnostic improvement was committed at `d9bed08fbf947a92e2786c2b8ddb6ee6619f7c4d`.
- At `d9bed08`, GitHub Actions run [52684774794](https://github.com/yanglangjun/quality-engineering-platform/actions/runs/52684774794) completed successfully, including real Docker executor integration and the complete pytest suite. Focused independent `/verify-commit d9bed08` verification passed: explicit `ContainerCleanupTimeout` diagnostics, preservation of original inspect output/timing fields, fail-closed behavior, FAIL-1 non-regression, and delayed-create cleanup were verified.
- The independent report noted a non-blocking timing characteristic: when a resource is never observed, the quiet-window budget and cleanup deadline share the same budget, so cleanup conservatively returns `ContainerCleanupTimeout` rather than confirming absence. This is fail-closed but can add waiting and wrap the original execution error. The unit test does not explicitly assert all copied timing/truncation fields; the independent controlled probe verified them.
- Stage 1 documentation calibration was independently accepted at `d9bed08` (PASS). The follow-up documentation-only commit corrects two repository-tree paths and refreshes this handoff status. Original Stage 1 is closed: f5afe51463f1348b1f18831a702d6739c7bd9678 passed exact-SHA read-only verification. The former Stage 2/Stage 1B gate is superseded by the integrated architecture roadmap and ADR-004; PostgreSQL foundation and Project Registry persistence are established, and the broader persistence model is rebuilt from an empty business database without importing historical data.

## 3. RuoYi fixture and known baselines

- RuoYi SB3 is the first target fixture.
- The API discovery source-scan baseline recorded **147 endpoints across 24 controllers**.
- `SysUserController` has **13 controller methods mapping to 14 endpoint assets**, because `getInfo` maps to two paths.
- This is a source-scanning baseline, not proof of live HTTP behavior.
- The RuoYi fixture at `.workspace/ruoyi` is immutable input for verification. Claude Code must not modify its source, configuration, database scripts, build files, or maintained assets. Runtime outputs must be disposable and preferably outside the fixture.

## 4. Collaboration and repository operating rules

These are binding project decisions, also encoded in `AGENTS.md`, `CLAUDE.md`, and the testing strategy documents.

### Roles

- **ChatGPT:** primary implementation agent; responsible for design, code, tests, commits, and pushing changes.
- **Local Claude Code:** independent verification agent only. It may inspect, execute checks, gather evidence, and report. It must not edit maintained project assets, fix defects, stage, commit, or push.
- **Human project owner:** makes product/acceptance decisions and authorizes changes to project policy.

### Git workflow

- Shared development branch is `main`. Do not create or switch branches unless explicitly authorized.
- GitHub `main` is the source of truth.
- Before writing, check the current main SHA and build commits against that exact parent. Do not overwrite a newer head.
- This environment previously could not resolve GitHub through local shell networking; GitHub Connector/API access and GitHub Actions were available. Do not pretend a local clone/test succeeded if it did not. Recheck available access rather than assuming the limitation is permanent.
- Prefer atomic multi-file commits through Git tree/commit/ref operations when editing multiple repository files.

### Development cadence and communication

- Work in coherent batches and maintain forward momentum.
- Avoid excessive decomposition, repeated approval gates, and stopping after every small edit.
- Pause for material architecture decisions, external blockers, data-integrity/security risks, or important acceptance decisions.
- Do not ask the user to repeat context already present in this document or the detailed specs.
- For complex tasks, clarify the goal and constraints, then decompose into responsibilities and execution steps; avoid one-shot speculative plans.
- When preparing Claude Code verification instructions, put all instructions in one directly copyable code block.
- Keep Claude prompts concise: use `/verify-commit <target-sha>` because the command/skill encapsulates standard verification. Add only the stage-specific checks not already covered.
- Do not ask Claude to perform a full independent audit after every low-risk commit.

## 5. Mandatory layered testing strategy

**Core rule: GitHub Actions executes deterministic tests; local Claude Code verifies complex/non-deterministic behavior not reliably covered by CI.**

### GitHub Actions

Default execution environment for:
- Unit tests.
- Deterministic integration and regression tests.
- Stable fixture/boundary/security tests.
- Static checks, lint, type, syntax, and compile checks when configured.
- Any new test that can run reliably in hosted CI.

Do not leave deterministic tests local-only merely because CI configuration is inconvenient. Environment dependence alone does not imply non-determinism: if the environment can be provisioned reproducibly in CI, automate it there.

### Local Claude Code

Reserve for:
- Real local Docker/RuoYi/runtime behavior not provisioned in CI.
- Cross-process, crash/restart, durable recovery, and stateful fault injection.
- Complex concurrency/race probes requiring repeated observation.
- Timing-sensitive/external-system behavior and exploratory acceptance requiring judgment.
- Independent stage acceptance of high-risk persistence, security, authorization, or execution-isolation changes.

Convert stable findings from local exploratory tests into deterministic CI regression tests where practical.

### Evidence integrity

- Inspect the GitHub Actions run for the exact target SHA after each pushed commit.
- A green workflow proves only the checks it actually ran.
- `PASS`, `FAIL`, `BLOCKED`, and `SKIPPED` are distinct. Skipped/blocked is never passed when required.
- Never weaken assertions, hide failures, or skip tests to obtain a green build.
- Do not rerun the full deterministic suite locally by default when CI already passed for the exact SHA.
- Use `/verify-commit <SHA>` for important stage acceptance; Claude checks CI evidence and focuses local work on uncovered complex risks.

Canonical policy: `docs/development/VERIFICATION_STRATEGY.md`; operational skill: `.claude/skills/testing-strategy/SKILL.md`.

## 6. Current repository snapshot

At the time this document was last reviewed:

- `main` head: `9056832a50a9a2a5978495051281702a803a4bc2`.
- `dd502c8` introduced `.github/workflows/quality-engine-tests.yml`; `7bf1af9` established CI-first layered testing governance; `9ef3a51` added this durable project context handoff.
- The latest exact-SHA workflow run is [52679673936](https://github.com/yanglangjun/quality-engineering-platform/actions/runs/52679673936) for `9056832a50a9a2a5978495051281702a803a4bc2`: dedicated real Docker executor integration **2 passed, 0 failed** (6.33 seconds), followed by **515 passed, 3 skipped, 0 failed** in the complete pytest suite (Ubuntu, Python 3.11; 38.55 seconds).
- The three skips in the default pytest invocation include the opt-in Docker tests (already run and passed in the dedicated real-Docker L2 step) and the RuoYi runtime test, which remains unprovisioned. Skipped tests are not counted as passes.
- The operator resolution endpoint is covered both by route-level authorization/configuration tests and a deterministic integration test using the real durable service and JSON task repository.
- This CI result is a snapshot for `9056832` only. Always inspect the latest run for the exact commit being changed or accepted.

## 7. How to use and maintain this context

At the start of a new ChatGPT or Claude Code work session:

1. Read this file first for project continuity.
2. Read `AGENTS.md` and `CLAUDE.md` for mandatory operating boundaries.
3. Read the relevant detailed specification(s) and inspect current source/tests for the task.
4. Check the latest `main` SHA, recent commits, workflow result, and working-tree state before making claims about current status.
5. Treat dated status and SHA values here as a snapshot, not live facts.

Update this file when:
- Product direction or architecture boundaries change.
- A stage starts, completes, or changes acceptance status.
- A key design/security/data-integrity decision is made.
- A new blocker or material risk is discovered/resolved.
- The active next step changes.
- A new testing/verification policy is adopted.

When updating:
- Keep confirmed decisions separate from hypotheses and open questions.
- Include exact commit SHA, test counts, environment, and workflow URL for acceptance claims.
- Do not delete useful historical context; move superseded facts into a short history note when necessary.
- Avoid copying every implementation detail here. Link to the canonical specification instead.

## 8. Long-term architecture: defect-to-regression learning loop

**Decision (2026-12-30):** Establish a formal Defect-to-Regression capability as both an internal engineering governance mechanism and a future platform product capability. Important defects found by local Claude Code, human testers, customers, or automated checks must be captured with evidence, analyzed, and—where reliably automatable—converted into durable regression assets. A defect report or AI-generated test proposal is not itself a validated regression asset.

### 8.1 Two separate validation domains

- **Platform-under-development validation:** GitHub Actions owns deterministic tests for this repository, including unit, integration, regression, static, boundary, and reproducible infrastructure tests. Stable defects in platform code should normally produce regression tests in this repository and run in CI.
- **Customer-project quality validation:** Customer projects are external systems, not assets whose build/test lifecycle this repository controls. The platform connects to authorized customer projects and runs their source/runtime analysis and tests in an isolated local Docker execution environment (or another explicitly configured customer-controlled environment). Do not make customer-project build/start/test execution a default GitHub Actions responsibility. RuoYi under .workspace/ruoyi is a read-only customer-project fixture used to exercise this integration boundary; it is not an internal CI application to be built and tested as part of every platform workflow.
- These domains may share test models, execution engines, evidence formats, and regression concepts, but must retain project ownership, execution location, permissions, and data-isolation boundaries.

### 8.2 Defect-to-Regression lifecycle

The intended lifecycle is:

**Discovered → Recorded → Triaged/Analyzed → Regression Designed → Implemented → Validated → Promoted → Maintained/Retired.**

A defect record should preserve, where available: stable defect ID; project/tenant scope; source (Claude Code, human, customer, CI/automated check); reporter and timestamps; affected platform/customer revision; environment/runtime fingerprint; observed and expected behavior; reproduction steps, inputs and preconditions; severity and impact; root-cause analysis with confidence and unknowns; original logs, traces, screenshots, reports and artifact references; affected quality assets; fix commit/release; and linked regression design, implementation and execution evidence.

The conversion workflow must distinguish defect intake from test promotion. AI may summarize, classify, propose root causes, generate reproduction steps, and draft regression designs, but these remain proposals until reviewed and validated. Human approval is required for promotion in the initial product design. Free-form Claude/AI narratives are not authoritative execution outcomes.

### 8.3 Regression asset quality gates

A regression is eligible for promotion only when:
1. The original defect has sufficient evidence and a clear expected behavior, or remaining uncertainty is explicitly documented.
2. The test has a deterministic or explicitly controlled oracle and isolated data/environment prerequisites.
3. It demonstrates defect sensitivity: the original faulty behavior is detected using a pre-fix revision, controlled fault injection, a minimized reproducer, or equivalent independent evidence.
4. It passes against the corrected behavior and is repeatable at its assigned execution layer.
5. It links to the defect, affected project/revision, relevant quality assets, test implementation, and actual execution evidence.
6. Ownership, data permissions, secrets, customer isolation, retention, and execution location are defined.

Use explicit states such as discovered, triaged, regression_designed, implemented, validation_pending, promoted, blocked, and retired. Blocked or validation_pending must never be reported as promoted/passed. Preserve superseded tests and history rather than silently deleting quality knowledge.

### 8.4 Where promoted regressions execute

- Platform-code defects: add deterministic regression tests to this repository and execute them in GitHub Actions whenever feasible.
- Customer-project defects: store regression intent/assets under the owning customer project and execute them in that project's authorized isolated local Docker/runtime environment. Do not upload customer source, secrets, or private runtime data to GitHub Actions merely to reuse the platform CI workflow.
- Shared platform adapter/engine defects exposed by customers: create a sanitized, minimal fixture or synthetic reproducer for platform CI where possible, while retaining original customer evidence under its access controls. The sanitized fixture must preserve triggering semantics without copying confidential customer data.
- Non-deterministic, timing-sensitive, external-system, or operational scenarios: retain an explicitly classified manual/assisted regression when automation is not yet trustworthy. Reassess periodically; do not force flaky tests into required gates.

### 8.5 Product architecture direction

The future platform capability should connect DefectRecord and evidence/provenance; triage, root-cause analysis, and impact links; regression design and review; P4 TestScenario/TestCase or a compatible regression-asset abstraction; execution profile/environment binding; P5 VerificationRun/ExecutionRecord/TestCaseResult and durable artifacts; and defect-to-test-to-run traceability, recurrence detection, and lifecycle governance.

Avoid duplicating P4 design-time test assets or P5 execution/result records. Defect management owns the defect lifecycle and links to existing test assets; P4 owns reusable test intent; P5 owns execution and actual outcomes. Define explicit cross-links and invariants before implementation. This is a long-term architecture direction, not authorization to build the entire subsystem immediately.

### 8.6 Incremental adoption roadmap

1. **Engineering practice now:** Every material issue found by Claude Code, a human, or CI is recorded with reproduction evidence and disposition. During fixes, assess whether a regression test can be added; stable platform defects should become CI tests. Record cases that cannot yet be automated and why.
2. **Repository governance next:** Maintain a lightweight defect-to-regression register or structured issue template and link it to commits, tests, and exact-SHA CI evidence. Avoid a parallel heavyweight database before the product model is designed.
3. **Platform foundation later:** Define DefectRecord, evidence provenance, lifecycle, traceability, review/promotion, and regression links as formal domain models and repositories. Integrate with P4/P5 rather than duplicating them.
4. **Product capability later:** Add AI-assisted triage and regression-design proposals, human review, controlled execution in the correct customer environment, and recurrence/prevention effectiveness reporting.

Acceptance of this architecture direction does not mean the feature is implemented. Detailed implementation requires a dedicated specification and staged design review.


## 9. Documentation calibration snapshot (2026-12-30)

**Reviewed baseline:** `main` at `aa2276d08c78bf7ad15c2602b0811d678fa3ad4d`.

- Exact-SHA GitHub Actions workflow #52682029411 completed successfully. The complete job logs/test totals were not retrieved during this review; do not reuse historical test counts as current-SHA totals.
- At this historical 2026-12-30 checkpoint, the frontend was `backend/quality-engine/src/api_discovery/web/server.py` plus `web/static/index.html`; the statement that no standalone React/Node frontend existed describes only that checkpoint. The repository now contains a standalone React/TypeScript/Vite frontend scaffold under `frontend/`.
- P3 AI analysis is implemented and has a connected browser workflow; P4 test asset management is implemented in the backend but only partially exposed in the browser.
- P5 execution/result foundations and P6 governance/repair service layers exist. Their existence must not be described as complete Web productization. Execution launch is disabled in the current UI and its server route returns `503 execution_unavailable`; P6 governance/repair workflows have no complete browser surface.
- Historical snapshot only (observed before the PostgreSQL Project Registry cutover): persistence was SQLite for the Project Registry plus JSON repositories and filesystem artifacts. This is not the current platform status; PostgreSQL is now used for the Project Registry, and the redesigned persistence target is defined by ADR-004 and PERSISTENCE_ARCHITECTURE.
- The code-defined default data root is `.workspace/platform/`. No local `.workspace` runtime contents were inspected in this review.
- The former four-stage sequence is historical and superseded. The active implementation sequence is the integrated architecture roadmap; PostgreSQL foundation and Project Registry persistence are established, while the broader persistence model is rebuilt from an empty business database without importing legacy records.
- These four documents were listed as current-state references in the 2026-12-30 snapshot. Their dated content should be read as historical where superseded; current architecture and persistence decisions are governed by [ADR-004](docs/architecture/ADR-004-no-historical-data-migration.md), [Persistence Architecture](docs/architecture/PERSISTENCE_ARCHITECTURE.md), and the integrated implementation roadmap.

Historical status notes elsewhere in this file are preserved as historical snapshots. When a historical SHA or CI result differs from the reviewed baseline, the exact SHA controls the scope of that evidence.


## 10. Historical architecture calibration — Stage 1B

- Original Stage 1 documentation calibration: **historical checkpoint / PASS** at f5afe51463f1348b1f18831a702d6739c7bd9678. Exact-SHA CI Run 52689928662 succeeded; independent follow-up verification passed. This SHA is not the current implementation baseline.
- Stage 1B was a historical, Markdown-only documentation calibration increment; it is closed as a historical checkpoint and is not the active work item.
- The historical Stage 1B documentation clarified the Autonomous Quality Engineering System positioning, three core systems, eight logical layers, capability evidence, PostgreSQL target boundaries and eight-stage evolution. Current implementation priorities are governed by the integrated architecture roadmap and current stage specifications.
- The statement that Stage 1B did not implement PostgreSQL was accurate only at that historical checkpoint; PostgreSQL foundation and the Project Registry application cutover have since been implemented.
- The former Stage 2 PostgreSQL migration gate is superseded. Follow the current integrated roadmap and ADR-004; do not treat historical stage labels as active authorization.
- Canonical target architecture: docs/architecture/AUTONOMOUS_QUALITY_ENGINEERING_ARCHITECTURE.md.
- Historical domain/data reference: `docs/architecture/QUALITY_DOMAIN_AND_DATA_ARCHITECTURE.md`; its former migration/cutover proposals are superseded by ADR-004 and `PERSISTENCE_ARCHITECTURE.md`.


## 11. Durable collaboration automation workflow (2026-12-30)

**This section is the default collaboration model for every new ChatGPT conversation.** The canonical detailed contract is `docs/REPOSITORY_AUTOMATION_WORKFLOW.md`; `WORKFLOW.md` and `CLAUDE.md` are aligned with it.

### End-to-end flow

1. ChatGPT plans and implements changes in this public repository, committing directly to `main`.
2. Every Claude acceptance task is bound to the exact full 40-character SHA of the implementation commit.
3. ChatGPT publishes the task/prompt to the private transport repository `yanglangjun/-qe-collaboration`.
4. The local qe-monitor watches that repository, detects and retrieves the task, and starts an independent Claude verification thread.
5. Claude performs verification only and writes its complete report to a local file at the destination specified by the qe-monitor integration contract.
6. qe-monitor collects that local report and publishes it back to the private collaboration repository.
7. The user explicitly triggers ChatGPT to retrieve and review the report. ChatGPT checks task identity, exact target SHA, acceptance criteria, and exact-SHA CI evidence.
8. The user makes the final acceptance/continuation decision. A Claude PASS does not itself authorize the next stage; ChatGPT must not automatically inspect reports or start another development round.

### Responsibility boundaries

- **ChatGPT:** planning, implementation, maintained-document updates, public `main` commits, task prompt preparation/publication, and report review only when explicitly triggered by the user.
- **qe-monitor:** private-repository monitoring, task retrieval, Claude dispatch, local report collection, and report return.
- **Claude Code:** independent exact-SHA verification and local report creation only. No maintained-asset modification, bug fixing, Git staging/commit/push, or direct report publication.
- **User:** product/scope decisions, explicit report-review trigger, and final acceptance authorization.
- **Private collaboration repository:** transport for tasks and reports; it is not the public code source of truth and not an approval mechanism.

### Operational invariants

- The task and returned report must preserve a stable task identity and exact target SHA. Never substitute a moving branch name for the target SHA.
- GitHub Actions owns deterministic/repeatable tests. Claude focuses on complex, non-deterministic, real-environment, or independent acceptance checks not reliably covered by CI. Standard `/verify-commit <SHA>` should not redundantly rerun the full deterministic suite by default.
- The private collaboration repository and qe-monitor integration contract define the concrete task schema, intake path, report destination, and return convention. Inspect their current documentation before publishing a task; never guess paths, filenames, or payload formats.
- Claude writes the report locally and stops. qe-monitor is the only report-return actor. Claude must never commit or push reports.
- No automatic approval, stage transition, or next-round implementation follows report publication.
- If repository instructions conflict, reconcile them before dispatch. The current `docs/REPOSITORY_AUTOMATION_WORKFLOW.md` and `CLAUDE.md` supersede historical wording that asks Claude to push reports.

### New ChatGPT conversation startup

Read `AGENTS.md`, `PROJECT_CONTEXT.md`, `WORKFLOW.md`, `CLAUDE.md`, and `ACCEPTANCE.md` before development or verification planning. Then inspect the current `main` SHA and active-stage specifications. Before creating an acceptance task, inspect the private collaboration repository and qe-monitor integration contract for the current transport details. Do not assume a previous report was reviewed or a stage accepted unless the user explicitly triggered that review.

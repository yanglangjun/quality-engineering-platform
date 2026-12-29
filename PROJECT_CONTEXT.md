# Project Context — Durable Handoff

**Purpose:** Preserve the project's current product intent, architecture, decisions, collaboration rules, and active work so a new ChatGPT conversation can resume without relying on prior chat history.

**Last reviewed:** 2026-12-29  
**Source of truth:** GitHub `main`; detailed specifications and source code take precedence over this summary.  
**Current baseline at authoring:** `7bf1af9659f7639145e7b12552cfcbf3f4f6a237`.

> This document is a maintained handoff snapshot, not a substitute for reading the relevant specification, implementation, tests, and commit history. Update it when a major decision, stage, acceptance result, or next-step priority changes. Always replace stale SHA/status statements with evidence from the current repository.

## 1. Product intent and boundaries

The accepted product direction is **an AI-driven software quality engineering platform**.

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

- Recent work includes durable execution task lifecycle, worker startup/rollback safety, startup reaper handling, read-only task APIs, a regression execution workbench UI, quarantine of unreadable P5 run state, and fail-closed operator revalidation/resolution.
- Relevant recent commit subjects are visible in `main` history. The latest code history before governance docs includes the v3.4.2.1/v3.4.2.2 operator quarantine resolution work.
- The current active engineering thread is **operator quarantine resolution auditability and crash recovery**. Existing work has metadata persistence, fail-closed revalidation, repository-level guards, and replay/security tests; do not assume the full append-only audit/event and crash-recovery protocol is finished.
- Known outstanding design/implementation risks identified during review before this context snapshot:
  1. Preserve the original quarantine reason as historical fact rather than clearing it on resolution.
  2. Add a separate append-only operator-resolution audit event, rather than relying only on mutable task fields/diagnostics.
  3. Define durable intent/commit/event recovery so an interrupted resolution cannot silently lose audit evidence or release a task prematurely.
  4. Ensure idempotent replay requires exact matching resolution identity and operator/reason/version context; mismatches must conflict.
  5. Ensure adapter checks fail closed for missing, false, null, malformed, or exceptional responses.
  6. Avoid holding blocking repository/plan locks while calling external adapters; revalidate task version/state/fingerprint after the call.
  7. Persist executor resource identity sufficiently to validate real LocalProcess/Docker resources after restart; do not replace this with a fake always-true recovery adapter.
  8. Connect service/API authorization and recovery wiring only after the storage protocol and real resource ownership model are sound.
  9. Preserve compatibility with historical JSON records, including malformed legacy audit strings, without making all task listing/recovery fail.
  10. Add race, multiprocess, corruption, stale-plan, missing-run, and adapter-failure coverage.
- Treat this list as a review-derived risk register, not a claim that no subsequent commit has addressed any item. Recheck the current code, tests, and latest commit before implementation.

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

At the time this document was written:

- `main` head: `7bf1af9659f7639145e7b12552cfcbf3f4f6a237`.
- Previous commit `dd502c8e00151bbeed0c0396eb684d2999ec6ddd` introduced `.github/workflows/quality-engine-tests.yml`, enabling hosted Python test execution on push.
- Commit `7bf1af9` added the repository-wide layered testing governance documents and skills.
- The CI workflow run for `7bf1af9` completed successfully: **469 passed, 3 skipped, 0 failed** (Python 3.11, Ubuntu; 12.26 seconds in the recorded run).
- The three skips were opt-in Docker/RuoYi runtime tests whose required local environment prerequisites were not available in that hosted run. They are not counted as passes.
- This CI result is a snapshot for that SHA only. Always inspect the latest run for the exact commit being changed or accepted.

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

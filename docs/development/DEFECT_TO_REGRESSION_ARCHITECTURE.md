# Defect-to-Regression — Long-Term Architecture Direction

**Status:** Accepted architecture direction; implementation deferred to staged specifications  
**Decision date:** 2026-12-30  
**Scope:** Defect intake, evidence provenance, analysis, regression conversion, validation, promotion, and traceability across platform and customer projects.

## 1. Purpose

A defect found by Claude Code, a human tester, a customer, or an automated check must not disappear after a fix or one-time acceptance. Important findings should become durable quality knowledge and, when reliably automatable, executable regression protection.

The goal is a closed learning loop:

**Discovery → Defect record → Analysis → Regression design → Implementation → Validation → Promotion → Continuous execution → Recurrence/retirement governance.**

This capability serves two purposes:
- Internal engineering governance: reduce repeated local independent verification by converting stable platform defects into automated regression tests.
- Future customer-facing product capability: help customers convert discovered defects into project-owned regression assets and prevent recurrence.

This document records architecture direction. It does not authorize immediate implementation of a complete defect-management subsystem.

## 2. Non-negotiable ownership and execution boundaries

### 2.1 Platform-under-development

The quality-engineering-platform repository owns its own code and deterministic regression suite. Platform defects should normally be fixed with a regression test in this repository and executed in GitHub Actions. CI is the default quality gate for deterministic platform behavior.

### 2.2 External customer projects

Customer projects are external systems. The platform does not own their source lifecycle, CI configuration, build permissions, secrets, or deployment pipeline. Customer project build/start/test execution must not be assumed to belong in this repository's GitHub Actions.

The platform connects to an authorized customer project and executes its scans/tests in an isolated local Docker environment or another explicitly configured customer-controlled runtime. RuoYi in .workspace/ruoyi is a read-only customer-project fixture for validating this integration boundary, not a platform-owned CI application. Do not modify its maintained source/configuration/build/database assets as part of verification.

### 2.3 Shared engine defects discovered through customers

If a customer project reveals a defect in a shared platform component (scanner, adapter, executor, parser, persistence, etc.), preserve the original customer evidence under customer access controls. Where possible, create a minimal sanitized fixture or synthetic reproducer that retains the defect-triggering semantics and add it to platform CI. Never copy confidential source, secrets, or private customer data into CI merely for convenience.

## 3. Defect record and evidence provenance

A future DefectRecord should support at least:

- Stable defect ID and tenant/project ownership.
- Discovery source: local Claude Code, human, customer, CI, or automated runtime monitor.
- Reporter, created/updated timestamps, status, severity/priority, and affected component.
- Platform version/commit or customer project revision; environment/runtime fingerprint and execution profile.
- Observed behavior, expected behavior, reproduction steps, preconditions, inputs, and trigger conditions.
- Root cause, confidence, alternatives considered, and unresolved questions.
- Evidence references: logs, traces, screenshots, request/response captures, reports, artifacts, and hashes/metadata where appropriate.
- Links to affected quality assets, tests, execution tasks/runs, releases, and fix commits.
- Security classification, retention, access policy, and redaction status for customer evidence.

Evidence must retain provenance. Distinguish original machine-captured evidence, human observations, and AI-generated summaries/hypotheses. An AI or Claude narrative alone cannot establish a formal PASS/FAIL result or replace original evidence.

## 4. Lifecycle and state semantics

Recommended lifecycle:

1. discovered — a finding exists but may be incomplete.
2. recorded — defect identity and available evidence are captured.
3. triaged — ownership, impact, severity, and disposition are assigned.
4. analyzed — reproduction conditions/root cause are sufficiently understood, with uncertainty recorded.
5. regression_designed — expected behavior, trigger, oracle, and execution layer are specified.
6. implemented — automated or assisted regression implementation exists.
7. validation_pending — evidence that the regression catches the original defect and passes after the fix is incomplete.
8. promoted — accepted as a maintained regression asset and scheduled in the appropriate execution profile.
9. blocked — automation or validation is prevented by an explicit constraint.
10. retired — no longer active, with reason and history preserved.

State transitions must be explicit and auditable. blocked, validation_pending, and implemented are not equivalent to promoted. A manual/assisted regression may be retained when automation is not reliable; do not force flaky checks into required CI gates.

## 5. Defect-to-regression quality gates

Before promotion, require:

- A clear expected behavior and sufficient reproduction evidence, or an explicit record of remaining uncertainty.
- A stable test oracle and controlled data/environment prerequisites.
- Defect sensitivity: demonstrate that the regression detects the original faulty behavior using a pre-fix revision, controlled fault injection, minimized reproducer, or equivalent independent evidence.
- Post-fix correctness: the regression passes against the corrected behavior.
- Repeatability at its assigned execution layer; timing-sensitive tests should use controlled synchronization/observation rather than arbitrary sleeps wherever practical.
- Traceability from defect to affected project/revision/assets, regression design/implementation, and actual execution evidence.
- Defined ownership, authorization, data isolation, secrets handling, retention, and execution location.

If pre-fix evidence cannot be safely or practically reproduced, record that limitation and do not claim the regression has proven sensitivity to the original defect.

## 6. Regression placement matrix

| Finding | Regression destination | Execution location |
|---|---|---|
| Platform code logic defect | Repository unit/regression test | GitHub Actions |
| Platform API/persistence defect | Repository integration test | GitHub Actions when deterministic/provisionable |
| Platform Docker executor defect | Sanitized Docker integration regression | GitHub Actions when runner can provision it |
| Customer business/API behavior defect | Customer-project TestScenario/TestCase or compatible regression asset | Authorized local Docker/customer runtime |
| Customer-specific source/framework edge case | Customer-owned fixture and regression asset | Customer project runtime; sanitized shared reproducer may also enter platform CI |
| Shared scanner/parser defect found on customer code | Sanitized source fixture plus platform regression | GitHub Actions; original customer evidence remains access-controlled |
| External service, operational, or inherently nondeterministic defect | Assisted/manual regression until reliable automation exists | Authorized environment, explicitly labeled |

A customer project may use GitHub Actions only if the customer independently chooses, authorizes, and controls that integration. It is not a default assumption of this platform's own CI.

## 7. Integration with existing architecture

Avoid duplicating existing domain responsibilities:

- **Defect management (future):** defect identity, intake, triage, root-cause analysis, evidence provenance, lifecycle, ownership, and links.
- **P4 Test Asset Management:** reusable design-time test intent, TestScenario, TestCase, steps, assertions, review lifecycle, and coverage. Execution outcomes must not be written into these definitions.
- **P5 Execution and verification:** execution requests, profiles/adapters, task/run lifecycle, actual results, reports, logs, and artifacts.
- **D3 Quality Asset Versioning:** immutable project revisions, discovered assets, fingerprints, diffs, and impact links.

Defect management should reference P4/P5/D3 records through stable IDs/refs and explicit project/revision scope. It must not duplicate test definitions, execution outcomes, or discovery facts. Formal model/repository/API contracts require a dedicated detailed specification before implementation.

## 8. AI and human responsibilities

AI may assist with deduplication, classification, impact suggestions, root-cause hypotheses, reproduction-step drafting, regression design, test code drafts, and result explanation. AI output must be labeled with provenance and confidence. Human review/approval is required before promotion in the initial product design.

Execution outcomes are determined by the actual runner, structured result parser, and persisted evidence. Neither AI text nor a manually pasted Claude report can directly create an authoritative passing regression run.

## 9. Adoption roadmap

### Phase 0 — Engineering practice (adopt immediately)

- For every material finding, preserve a concise defect record and original evidence.
- Link the fix commit and tests.
- Decide whether the issue is platform-owned or customer-project-owned.
- Add a regression test whenever a stable reproducer can be created.
- Record why a finding remains manual, blocked, or non-automatable.

### Phase 1 — Lightweight repository governance

- Introduce a lightweight defect-to-regression register or issue template, not a parallel heavyweight subsystem.
- Track source, scope, evidence, fix SHA, regression test reference, exact-SHA CI or local runtime evidence, and promotion status.
- Review unconverted material findings at coherent stage boundaries.

### Phase 2 — Domain foundation

- Specify DefectRecord, evidence references/provenance, state transitions, tenant/project ownership, traceability, review/promotion, and repository contracts.
- Define links to D3 project revisions/assets, P4 test assets, and P5 execution records.
- Specify retention, redaction, authorization, and customer data isolation before storing customer evidence.

### Phase 3 — Product capability

- Add AI-assisted triage and regression-design proposals.
- Add human review and promotion workflows.
- Execute promoted customer regressions in the correct authorized local Docker/runtime profile.
- Track recurrence, regression effectiveness, and quality trend/history.

## 10. Success measures

Measure quality, not just automation volume:

- Percentage of material defects with preserved reproduction evidence.
- Percentage of eligible defects converted to validated regressions.
- Percentage of promoted regressions with demonstrated pre-fix defect sensitivity.
- Regression recurrence rate after promotion.
- Flaky/blocked/skipped rate by execution layer.
- Reduction in repeated manual verification for already-covered platform behavior.
- Traceability completeness from defect to fix, test asset, execution, and evidence.

Do not optimize for a high automation percentage at the expense of reliable assertions, customer isolation, or evidence integrity.

## 11. Related specifications

- docs/development/VERIFICATION_STRATEGY.md
- docs/development/P4_TEST_ASSET_MANAGEMENT_SPECIFICATION.md
- docs/development/P5_1_EXECUTION_FOUNDATION_SPECIFICATION.md
- docs/development/P5_2_DOCKER_EXECUTION_SPECIFICATION.md
- docs/development/P5_3_RUNTIME_VERIFICATION_SPECIFICATION.md
- docs/development/D3_QUALITY_ASSET_VERSIONING_SPECIFICATION.md

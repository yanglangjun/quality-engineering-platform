# Engineering Upgrade Roadmap

## Objective and sequencing

The roadmap has two connected tracks:
- **Engineering foundation (Stages 1–4):** accurate product/data architecture, persistence migration, completion of the current browser product, then migration of the accepted frontend workflows to the independent AI Engineering Workspace React frontend.
- **Autonomous growth (Stages 5–8):** capture experience, govern reusable knowledge, independently evaluate intelligence/strategies, then enable controlled self-evolution.

All stages are strictly serial. The long-term target architecture does not authorize implementation before its stage. The unified end-user React frontend is owned by [ai-engineering-workspace](https://github.com/yanglangjun/ai-engineering-workspace); this repository remains the testing/quality backend and domain-capability repository.

## Stage 1 — Documentation and implementation baseline calibration

**Status: Closed / Independently Accepted.**

Markdown-only reconciliation of repository structure, implemented capability, frontend exposure, storage and the original four-stage sequence.

**Acceptance:** f5afe51463f1348b1f18831a702d6739c7bd9678, PASS. Exact-SHA CI Run 52689928662 succeeded.

## Stage 1B — Product architecture and data architecture deepening

**Status: Active. Scope: Markdown documentation only.**

- Establish Autonomous Quality Engineering System positioning.
- Define Quality Engineering, Quality Knowledge and Quality Intelligence responsibilities, with Quality Experience as the evidence-backed bridge.
- Define eight logical layers and modular-monolith boundaries.
- Reconcile current code-backed capability and persistence facts with target architecture.
- Publish PostgreSQL target boundaries, transaction/recovery invariants, migration risks and future-domain extension rules.
- Establish eight-stage roadmap and explicit decisions/deferred decisions.

**Prohibited:** Python/JavaScript/TypeScript/HTML/CSS/SQL changes; database/schema/CI/deployment/dependency changes; PostgreSQL migration; Agent Runtime, knowledge or strategy implementation; React setup. The independent verifier may not edit, stage, commit or push.

**Exit gate:** claims are grounded in the repository; current versus planned capabilities are unambiguous; Stage 2 has a bounded migration baseline; all changes are Markdown only; exact-commit CI succeeds; independent read-only exact-SHA acceptance passes.

## Stage 2 — PostgreSQL storage architecture migration

**Blocked until Stage 1B acceptance. Scope: backend persistence only.**

- Select persistence/migration tooling through an explicit ADR.
- Model current implemented domains relationally where identity, lifecycle, relationships, concurrency and query patterns require it.
- Use JSONB selectively for bounded, versioned nested payloads.
- Preserve task/run state machines, idempotency, event order, recovery, audit and evidence provenance.
- Keep artifact bytes, source checkouts, credentials and external executor state outside ordinary relational payloads.
- Migrate deterministically with backup, dry-run, restartability, reconciliation and tested restore.
- Do not implement future Knowledge/Intelligence workflows or frontend work in this stage.

**Exit gate:** source/target reconciliation complete; integrity, concurrency, recovery, backup/restore and compatibility tests pass; exact-SHA CI and independent acceptance pass.

## Stage 3 — Complete the existing HTML/JavaScript frontend

**Blocked until Stage 2 acceptance.**

Complete TestScenario/TestCase authoring and lifecycle; supported RegressionPlan-to-execution task workflows; VerificationRun, ExecutionRecord, TestCaseResult, TestReport and Artifact browsing; quality gates/history, Finding lifecycle, RepairTask/fix-commit/regression workflow, feedback and operations views. Every primary action must use real persisted backend behavior and handle permissions, validation, conflicts, loading/empty/error states and evidence navigation.

This stage completes the existing HTML/JavaScript implementation in this repository. Do not introduce React, Vite, Node-based frontend tooling, or a second frontend application here.

**Exit gate:** agreed user journeys work end to end; API/backend/browser/security/integration checks and exact-SHA independent acceptance pass. The accepted behavior and migration baseline must be documented for the next stage.

## Stage 4 — Migrate frontend workflows to AI Engineering Workspace

**Blocked until Stage 3 acceptance. Frontend implementation owner: ai-engineering-workspace.**

The independent unified React frontend is implemented only in [ai-engineering-workspace](https://github.com/yanglangjun/ai-engineering-workspace). Its approved baseline is React + TypeScript + Vite, React Router, TanStack Query, shadcn/ui, and Tailwind CSS; Vitest and Playwright provide frontend verification. Zustand is optional only when justified by a concrete shared client-state need.

For this repository, Stage 4 scope is limited to:
- Preserve and document the accepted backend API behavior and compatibility requirements needed by the migrated workflows.
- Support frontend integration through stable, documented API contracts.
- Remove or retire the legacy HTML/JavaScript user interface only when the corresponding workflows have been migrated, verified, and the retirement is explicitly included in an accepted change.
- Keep testing/quality domain behavior, persistence, execution, evidence, and backend tests in this repository.

Do not create a root-level frontend/, apps/web/, React app, or competing end-user UI in this repository. Do not move backend domain ownership into the frontend repository.

**Exit gate:** the unified frontend repository has an independent build and test pipeline; migrated workflows preserve Stage 3 accepted behavior; browser/API integration acceptance and exact-SHA independent verification pass; the legacy UI retirement (if in scope) is backed by migration evidence.

## Stage 5 — Quality Experience System

**Long-term planned; depends on Stage 4.** Capture normalized, evidence-backed experience from quality tasks, source revisions, plans, agent/tool actions, execution results, approvals and human feedback. Distinguish raw observations from normalized experience; retain provenance, scope, redaction, retention and reproducibility. Do not automatically publish knowledge.

## Stage 6 — Quality Knowledge System

**Long-term planned; depends on Stage 5.** Extract, validate, review, scope, version, publish, retrieve and monitor reusable knowledge. Support revision, downgrade and deprecation. Separate project-private, authorized shared engineering and platform meta-knowledge. Cross-tenant reuse is denied by default.

## Stage 7 — Quality Intelligence System

**Long-term planned; depends on reliable experience and knowledge.** Independently evaluate agent runs, test planning/selection, tools, RCA, knowledge usefulness and strategies. Manage strategy versions, controlled experiments, multiple metrics, baselines, guardrails, recommendations and auditable promotion/rollback. Agent self-report is never the sole evaluation oracle.

## Stage 8 — Self-Evolving Quality Engineering

**Long-term planned; depends on Stages 5–7.** Enable bounded automatic or human-approved strategy adjustments, canary rollout, monitoring, promotion and rollback within explicit permission, policy, budget and audit constraints. The deterministic quality engine remains authoritative for quality facts and gates.

## Serial execution rules

1. Work only on main; do not create or switch branches unless explicitly authorized.
2. Do not begin a later stage before the previous stage's exact-SHA independent acceptance passes.
3. Every stage ends with a precise scope, commit SHA, CI evidence and independent read-only acceptance.
4. Claude Code is an independent verifier only: no edits, fixes, staging, commits or pushes.
5. Correct blocking findings within the same stage. Do not turn non-blocking polish into endless revision cycles.
6. Document dependencies and defer them to their owning stage; do not bypass stage boundaries.

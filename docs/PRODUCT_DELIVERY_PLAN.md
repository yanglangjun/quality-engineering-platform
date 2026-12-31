# Product Delivery Plan

## Purpose and relationship to engineering stages

This document describes the user-facing product workflow and the frontend gaps to close. It does not override the integrated engineering sequence in [Integrated Architecture Implementation Roadmap](architecture/IMPLEMENTATION_ROADMAP_AND_DOMAIN_DECISIONS.md). Historical Stage 1B/Stage 2/Stage 3/Stage 4 sequencing below has been superseded.

The original baseline for this plan had one server-rendered/static HTML + JavaScript Web application under `backend/quality-engine/src/api_discovery/web/` and no standalone frontend. A root-level React + TypeScript + Vite scaffold has since been established; consult the current frontend architecture and repository state rather than treating this baseline description as current. Backend service/domain capabilities are materially broader than the current browser workflow.

The former serial sequence (Stage 1B documentation calibration → Stage 2 PostgreSQL migration → Stage 3 legacy HTML completion → Stage 4 React frontend) is a historical plan and is no longer active. The PostgreSQL foundation and independent React scaffold are established. Persistence is being rebuilt against an empty PostgreSQL business database under ADR-004; product delivery follows the integrated roadmap.

This plan's V1–V8 labels are product workflow groupings, not authorization to bypass those engineering gates.

## Delivery principles

- A product capability is not productized merely because a Python service or domain model exists.
- Every user action must call a real backend route and reflect persisted state; no mock-only screens or inert controls.
- Preserve explicit loading, empty, validation, conflict, unavailable, and server-error states.
- Display source revision, asset identity, execution provenance, and evidence links where relevant.
- Never infer a passed test from AI text, process exit alone, or an incomplete report.
- Preserve authorization, source isolation, secret handling, and execution safety.
- Deliver coherent batches; avoid unnecessary micro-slicing. Each completed product increment is independently verified against its exact commit.

## Current browser workflow

| Product area | Current state |
|---|---|
| Project list, Git Clone, branch selection, metadata editing, project detail | Implemented and connected |
| Revision/snapshot history | Implemented and connected |
| API and DTO/schema browsing, search, details, Evidence | Implemented and connected |
| API/schema relationship navigation | Implemented and connected |
| Revision Diff and impact display | Implemented and connected |
| AI risk analysis and proposal review | Implemented and connected |
| Convert approved AI proposals into test assets | Implemented and connected |
| Test asset list and selected lifecycle transitions | Partial; not full CRUD/authoring/review |
| Regression selection and RegressionPlan creation/view | Implemented and connected |
| Execution task list/detail | Partial |
| Execution launch and complete task control | Not available; launch is disabled and server reports `execution_unavailable` |
| VerificationRun / case result / report / artifact browser | Read-only list/detail, per-case outcomes, report provenance, artifact metadata and hash-verified artifact download implemented; no execution launch |
| Claude independent verification history and report browser | Task submission/status, durable project/revision-linked history, findings/evidence, filters and append-only human decisions implemented |
| Quality gates and quality history | No complete Web workflow |
| Finding lifecycle | No complete Web workflow |
| RepairTask / fix commit / regression verification | No complete Web workflow |
| Quality feedback and repair operations analytics | No complete Web workflow |

## Frontend-to-backend completion backlog

The following is the candidate scope for engineering stage 3. Prioritize complete user journeys rather than isolated pages.

### 1. Test asset workbench

- Create, edit, duplicate, review, approve, retire, and inspect TestScenario/TestCase.
- Edit ordered steps and assertions with validation.
- Navigate API/schema/risk links and coverage gaps.
- Surface optimistic-concurrency conflicts and preserve unsaved edits.

### 2. Regression plan and execution control

- Inspect and edit RegressionPlan selection/configuration where supported.
- Provide a real execution-start workflow only after the backend orchestration contract is ready.
- Show task/run lifecycle, progress, cancellation/retry where supported, and infrastructure errors distinctly.
- Do not leave an enabled control that cannot perform the advertised action.

### 3. Verification results and evidence

- Browse VerificationRun and ExecutionRecord.
- Browse TestCaseResult with passed/failed/error/skipped/unknown distinctions.
- Inspect TestReport summaries and parser/provenance information.
- Browse and safely retrieve ArtifactRecord files, logs, and JUnit evidence.
- Support incomplete/malformed report and missing-artifact states.

### 4. External independent verification

- Persist external Claude verification as a first-class, provider-neutral independent-verification record linked to the QEP project, repository URL, branch, exact commit SHA, immutable prompt snapshot/hash, execution task ID, provider/model metadata, report, findings and evidence.
- Keep the external task lifecycle (queued/claimed/running/completed/failed/blocked/cancelled), the agent's verification verdict (PASS/PASS_WITH_WARNINGS/FAIL/BLOCKED), and the human acceptance decision (pending/accepted/rejected/accepted_with_follow_up) as separate dimensions.
- Preserve the raw report snapshot and source evidence references; do not treat narrative findings as parsed TestCaseResult records.
- Provide project-scoped list/detail/history views and filters by revision, verdict and acceptance decision.
- Record human acceptance/rejection as append-only actor-attributed decisions; never let the agent set the human decision.
- Link an independent verification to P5 VerificationRun/TestReport only when an explicit, validated relationship exists. Never manufacture a P5 run or case outcomes from an external Markdown/JSON review report.
- Keep TestScenario/TestCase reusable intent separate from both P5 execution outcomes and external independent verification records.

### 5. Quality governance

- Evaluate/view policy-versioned QualityGate decisions.
- Browse quality history and revision-to-revision comparisons.
- Browse Findings, acknowledge/resolve/reopen where permitted, and inspect audit history.
- Preserve actor, revision, run, case, and evidence provenance.

### 6. Repair collaboration and feedback

- Create and manage RepairTasks from findings.
- Capture confirmed facts separately from hypotheses.
- Link fix commits and regression verification decisions.
- Browse repair workflow events, feedback timelines, and operations summaries.
- Keep task verification distinct from source Finding resolution.

## Product acceptance boundary

A workflow is considered productized only when:
1. The intended user can complete the workflow in the browser.
2. All primary actions are connected to real backend behavior and persisted records.
3. Validation, authorization, conflicts, failures, and unavailable dependencies are visible and correctly handled.
4. Evidence and provenance are navigable and consistent.
5. Relevant automated checks and independent acceptance pass for the exact commit.

Do not start the React migration as a shortcut for missing product behavior. Stage 3 must first close the agreed functional gaps in the current frontend, then Stage 4 can migrate the established workflows to React without changing backend semantics. The recommended Stage 4 stack is React, TypeScript, Vite, React Router, TanStack Query, Ant Design, Vitest and Playwright; Zustand is optional only if shared client state requires it.

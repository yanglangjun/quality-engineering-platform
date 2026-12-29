# Integrated Product Delivery Plan

## Purpose and current baseline

This plan makes the next delivery mode explicit: backend and frontend are developed together as user-visible, independently verifiable functional slices. It supplements the historical P0–P6 capability roadmap and supersedes the earlier assumption that a full web UI should be deferred until backend capabilities are complete.

Repository inspection at baseline `98aa6e51b862e998fceadf1d893aa17fe9bfce18` found the Python backend and its tests, documentation, Docker/RuoYi fixtures, and verification scripts, but no standalone frontend application or frontend build/test setup. P0–P6 therefore represent substantial backend foundations, not a finished user-facing product. P6.11's CLI implementation is present at this baseline; its implementation was previously reported as passing, but a detailed independent acceptance report/statistics were not available in the repository snapshot.

The next goal is not to build a collection of disconnected screens. It is to turn the existing capabilities into a coherent, usable quality-engineering workspace.

## Delivery rule: one functional slice, one commit, one acceptance

From this point forward, each planned product increment is a vertical slice:

1. Implement or extend only the backend contracts and domain behavior required by the slice.
2. Deliver the corresponding real frontend workflow in the same increment.
3. Connect the frontend to the actual backend and persisted data. Mock-only screens, static prototypes, and placeholder buttons do not count as delivered functionality.
4. Commit the complete slice as one independently verifiable commit on `main`.
5. Run independent read-only acceptance against that exact commit before declaring the slice complete or starting the next one.

Backend-first sequencing is allowed inside a slice when needed, but backend-only completion is not the product acceptance boundary. Existing P0–P6 backend foundations may be reused; they do not need to be rewritten merely to create a matching UI commit.

### Required acceptance evidence for every slice

- **User workflow:** a reviewer can complete the named task in the browser from a real application state, not just view a page.
- **Frontend:** production build, component/interaction tests, and browser-level tests for the slice's primary and important negative paths.
- **Backend:** relevant unit/API/service tests, validation and error behavior, and persistence/integrity tests where applicable.
- **Integration:** real frontend-to-backend contract checks; use the real RuoYi/Docker fixture when the workflow depends on it.
- **Traceability:** displayed project, revision, asset, run, finding, and evidence identifiers must resolve to the corresponding backend records; no fabricated demo data in acceptance.
- **Security:** cover authorization boundaries, untrusted source/model content, secret handling, and execution safety relevant to the slice.
- **Regression:** run the repository's standard `/verify-commit <SHA>` workflow plus slice-specific UI/browser checks. The verifier is read-only and must not modify the project or create commits.
- **Report:** PASSED/FAILED, exact target SHA, frontend and backend test totals, browser/integration results, defects, and non-blocking observations.

A slice is not accepted if its frontend is only a mock, if its primary action is not wired to the backend, or if the UI hides an authoritative backend failure.

## Planned vertical slices

The order below follows the end-user workflow. Slice boundaries can be adjusted after implementation discovery, but every completed slice remains one commit and one acceptance unit.

### V1 — Application shell and project workspace

**User outcome:** a user can enter the platform, create/register a project, inspect its basic identity, and navigate its revisions/workspace.

- Frontend foundation, navigation, shared layout, API client, loading/empty/error states, and responsive baseline.
- Project list, project registration/configuration, project detail, revision list, and source connection status.
- Backend project/revision APIs and persistence needed for real workflows; reuse existing revision identity where possible.
- Define frontend/backend contract conventions, environment configuration, and browser-test foundation.

**Acceptance:** register and reopen a project; view real revision metadata; validate form errors, unavailable source, empty state, and server errors.

### V2 — Quality asset explorer and change impact

**Status:** Implemented; independent acceptance identified defects D1–D7. Remediation and re-acceptance are in progress.

**User outcome:** a user can inspect discovered APIs and schemas, understand their relationships/evidence, and see what changed between revisions.

- API and DTO/schema lists, search/filter, detail panels, field constraints, source Evidence, and relationship navigation.
- Revision comparison with added/removed/modified assets and impact links.
- Backend query/read APIs and bounded source-evidence presentation.
- Preserve uncertainty and missing evidence explicitly; do not invent extracted facts.

**Acceptance:** browse real RuoYi-discovered assets, follow API-to-schema relationships, inspect Evidence, compare two revisions, and verify empty/ambiguous/error cases.

### V2.2 — Git project onboarding and metadata management

**User outcome:** users can open the pre-cloned RuoYi built-in project or clone a remote repository at a chosen test branch, then correct project metadata without re-registering.

- Initialize the existing local RuoYi checkout as a built-in project; initialization is idempotent.
- New projects enter through Git Clone. Discover remote branches first and require a branch selection before cloning.
- Bind a test branch to each project. Quality discovery and future test runs use that branch by default and record the exact commit SHA for each snapshot/run.
- Allow changing the configured test branch from project settings; refuse switching when the worktree is dirty.
- Standard language/framework dictionaries with dependent dropdowns, manifest-based detection, and server-side validation.
- Edit project name, language, framework, notes, and test branch.
- Migrate existing SQLite records additively and normalize known historical aliases such as `Jave` to `Java`.

**Acceptance:** existing RuoYi is automatically available as a built-in project; clone a real repository at a selected branch; verify branch identity and SHA; edit project metadata; reject invalid URL/branch/framework and dirty branch switching; verify restart persistence and that no clone or discovery writes occur inside the built-in source repository.

### V3 — AI risk analysis and proposal review

**User outcome:** a user can request AI-assisted change-risk analysis and test-design proposals, inspect their evidence, and approve/reject proposals deliberately.

- Provider-neutral model interface and provider configuration boundary.
- Scoped quality-context assembly, risk assessments, scenario/case proposals, structured validation, provenance, and review lifecycle.
- UI for starting analysis, progress/failure states, risk and evidence inspection, proposal comparison, and human review.
- Model output remains untrusted; proposals never silently become approved test assets.

**Acceptance:** run against actual project/revision context; verify asset/evidence references, schema rejection, provider failure, prompt-injection/untrusted-source handling, and explicit human approval.

### V4 — Test asset management

**User outcome:** a user can create, edit, organize, review, approve, retire, and inspect test scenarios/cases in the browser.

- Scenario/case list and detail, ordered steps, assertions, API/schema/risk links, lifecycle actions, and coverage view.
- Backend APIs over the existing P4 domain and persistence, with concurrency conflicts surfaced clearly.
- No UI-only duplicate source of truth.

**Acceptance:** full create/edit/review/approve/retire workflow, validation, stale-write conflict, coverage navigation, and persistence after reload.

### V5 — Verification execution and results

**User outcome:** a user can launch a run from approved test assets, monitor it, and inspect actual case results, reports, logs, and artifacts.

- Run configuration and launch, run list/detail, execution progress/status, cancellation where supported, case-level outcomes, report and artifact viewing.
- Backend orchestration and query APIs over the existing P5 execution engine.
- Clear distinction among passed, failed, error, skipped, unknown, and inconclusive; never infer pass from AI text or process exit alone.

**Acceptance:** execute the real RuoYi workflow through the platform; inspect persisted results/artifacts; exercise assertion failure, transport/infrastructure error, timeout/cancellation, and unavailable report paths.

### V6 — Quality governance workspace

**User outcome:** a user can understand quality over time, inspect quality-gate decisions, and manage findings with an auditable history.

- Quality dashboard, revision timeline/comparison, policy and gate status, finding list/detail, lifecycle actions, and audit history.
- Backend APIs over P6 gates, history, feedback timeline, and Finding records.
- Make policy identity, decision reasons, and source revision visible.

**Acceptance:** navigate from a revision trend to its persisted evaluation, run, case result, and finding; verify policy isolation, inconclusive status, stale updates, and immutable audit history.

### V7 — Repair collaboration workspace

**User outcome:** a user can turn a finding into a reviewable repair task, coordinate work, link a fix commit, and verify the fix with regression evidence.

- Repair task list/detail, confirmed facts versus hypotheses, assignee/progress/blocked/review/change-request workflow, fix commit association, regression verification, and finding resolution handoff.
- Backend APIs over P6 repair task, workflow, fix, and regression records.
- Keep task verification separate from human Finding resolution.

**Acceptance:** exercise the full auditable workflow, invalid transitions, stale sequence conflicts, mismatched fix/revision/run provenance, failed/inconclusive regression, and successful regression without automatic finding closure.

### V8 — Integrations and operational settings

**User outcome:** an engineering team can connect the platform to its delivery/observability workflow and manage operational configuration.

- CI status integration management and visible provider/connection status; reuse the provider-neutral P6.10 contract and P6.11 CLI.
- Runtime diagnostic ingestion configuration, starting with vendor-neutral OpenTelemetry/OTLP where a concrete end-to-end use case is defined.
- Provider credentials references, execution defaults, retention/diagnostic settings, and operational health.
- Vendor-specific integrations such as ARMS only when supported by real demand.

**Acceptance:** exercise an end-to-end supported CI status flow and, if OTLP is implemented in this slice, ingest and correlate a real trace/log/exception fixture with project/revision/run Evidence. Secrets must never be exposed in the UI or logs.

## Architecture and UX guardrails

- Keep the initial product a modular monolith; do not introduce microservices or distributed workers without demonstrated need.
- Establish a dedicated frontend application and a documented API boundary. Choose the framework/build/test stack during V1 after checking repository and deployment constraints; do not prematurely prescribe a stack.
- Use typed API contracts, consistent error envelopes, explicit loading/empty/error states, and server-authoritative state.
- Reuse existing domain models and services; avoid duplicating business rules in the browser.
- Every important UI action must have a real backend effect or be explicitly read-only. No decorative/inert controls.
- Preserve project/revision/evidence provenance throughout navigation.
- Keep authorization, secrets, and untrusted model/source content server-governed.
- Design for a focused single-project workflow first; defer multi-tenant administration and distributed execution until real usage requires them.

## Progress snapshot at baseline

| Area | Backend capability | Frontend product experience |
|---|---|---|
| P0–P2 discovery, relationships, revisions, impact | Implemented and verified | Exposed through the V2 quality asset workspace; independent acceptance pending |
| P3 AI quality engineering | Planned | Not yet implemented |
| P4 test asset management | Implemented, verified, frozen | Not yet implemented |
| P5 verification execution | Implemented, verified, frozen | Not yet implemented |
| P6.1–P6.10 governance and CI contract | Implemented, verified, frozen | Not yet implemented |
| P6.11 status CLI | Implemented at baseline; prior pass reported | No UI/provider management experience yet |
| V1 application shell and project workspace | Implemented and independently accepted | Implemented and independently accepted |
| V2 quality asset explorer and change impact | Implemented; acceptance remediation in progress | Implemented; acceptance remediation in progress |
| V2.2 Git project onboarding and metadata management | Implemented in current remediation batch; pending independent acceptance | Implemented; pending independent acceptance |
| V3–V8 vertical product slices | Planned | Planned |

The V1–V8 list is an initial delivery decomposition, not a promise that every slice will require exactly one commit regardless of scope. The governing rule is that each accepted slice is one complete frontend-plus-backend commit and one independent verification unit. If a slice proves too large, split it along a user-visible workflow boundary before implementation rather than shipping a backend-only half.

## Relationship to the historical roadmap

P0–P6 document the platform's capability and backend foundation history. This plan defines the next productization stage and its acceptance model. Where the older roadmap says to defer a complex web UI, this plan supersedes that guidance: frontend work now proceeds incrementally alongside backend capabilities, with no standalone UI-only phase at the end.

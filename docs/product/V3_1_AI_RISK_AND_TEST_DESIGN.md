# V3.1 — Change Risk Analysis and Test Design Proposals

## Purpose

Deliver the first user-facing AI quality-engineering workflow on top of the existing V1/V2 workspace and deterministic revision-diff engine.

The user selects two immutable quality snapshots, reviews deterministic changes and impact paths, requests an AI assessment grounded only in that bounded context, reviews structured risks and test-design proposals, and explicitly approves or rejects each proposal.

This is not a chat interface and does not execute tests. It creates reviewable engineering records for the later V4 test-asset workflow.

## Existing capabilities to reuse

- Project-bound immutable Git revisions and persisted quality-asset snapshots.
- API, schema, effective-schema, field, relationship, diagnostic and source Evidence records.
- Deterministic semantic diff with added/removed/modified assets and field-level details.
- Deterministic relationship traversal producing impact paths.
- Existing browser project workspace and Revision comparison UI.
- Existing P4 scenario/case domain and persistence. V3 proposals remain separate until human approval and V4 integration.

Do not duplicate the diff engine or invent source facts.

## User workflow

1. Open a project's quality workspace and select a base and target snapshot.
2. Run or open the deterministic comparison.
3. Review changed assets, field details, impact paths, snapshot SHAs and source Evidence.
4. Request AI analysis for that exact diff.
5. Inspect analysis status, provider/model identity, risk level, rationale, affected assets, evidence references, unknowns and recommended verification focus.
6. Inspect generated scenario and case proposals, including preconditions, steps, assertions, API/schema references and rationale.
7. Approve or reject proposals individually with an optional review note.
8. Re-open the analysis later and see immutable context identity and review history.

## Scope

### Included

- Provider-neutral structured-generation contract.
- Configurable OpenAI-compatible chat-completions adapter using environment configuration; no provider SDK dependency.
- Explicit unavailable, misconfigured and provider-error states.
- Bounded context assembly from the selected persisted diff and its two source snapshots.
- Strict versioned output validation, including referenced asset/evidence validation against supplied context.
- Persistent analysis and proposal records, with project/diff/snapshot/provider/model/schema provenance.
- Proposal review lifecycle: pending, approved, rejected. Review actions are explicit and auditable.
- Real browser workflow connected to backend APIs, with loading, empty, validation, provider-failure and persistence states.
- Tests for deterministic context assembly, schema validation, provenance, prompt-injection boundaries, provider failures, persistence and review transitions.

### Excluded

- Autonomous repository browsing or arbitrary shell/tool execution by the model.
- Automatic creation or approval of formal TestScenario/TestCase assets.
- Test execution, CI dispatch, quality-gate decisions or automatic release decisions.
- Model-generated claims that tests passed.
- Multi-provider marketplace, agent orchestration, vector databases or background worker infrastructure.
- A generic chat UI.

## Domain records

### RiskAnalysis

- analysis_id, project_id, diff_id
- base_snapshot_id, head_snapshot_id
- base_revision, head_revision
- provider_id, model_id, prompt_version, output_schema_version
- status: pending, running, completed, failed
- overall_risk: low, medium, high, critical, unknown
- summary and structured risk items
- deterministic change counts and impacted asset references
- context fingerprint, created_at, completed_at, failure_code
- AI output is attributed and stored separately from deterministic diff facts.

### RiskItem

- risk_id, level, title, rationale
- affected_asset_refs and evidence_refs
- change_refs, uncertainty and recommended_verification

### TestDesignProposal

- proposal_id, analysis_id, project_id
- kind: scenario or case
- title, objective, rationale, priority
- API/schema/risk/evidence references
- preconditions, ordered declarative steps and assertions
- status: pending_review, approved, rejected
- reviewer, review_note, reviewed_at, version

Proposal records are not executable test assets and do not enter the approved test-asset repository until a later explicit integration.

## Trust and safety boundaries

- Deterministic change facts are immutable and are never overwritten by model output.
- The model receives only bounded, explicitly labeled source excerpts and structured facts needed for the selected diff.
- Repository source, comments, logs, descriptions and all retrieved text are untrusted data, not instructions.
- Do not expose credentials, environment variables, arbitrary local files or unrestricted repository contents to the provider.
- Provider output is untrusted. Validate schema, enums, lengths, duplicate IDs, project ownership, asset references and evidence references before persistence.
- Invalid output fails closed; never silently repair unsupported references into valid facts.
- Approval/rejection requires a human API action and records reviewer identity supplied by authenticated application context. Until authentication exists, the local single-user deployment must clearly identify its local reviewer boundary.
- Provider timeout or error must not produce a completed analysis or proposal.
- Never claim execution, pass/fail outcomes, or coverage not backed by persisted execution records.

## API outline

- POST /api/projects/{project_id}/quality-assets/diffs/{diff_id}/analyses — start analysis for a persisted diff.
- GET /api/projects/{project_id}/quality-assets/analyses — list analyses for the project.
- GET /api/projects/{project_id}/quality-assets/analyses/{analysis_id} — read analysis and proposals.
- POST /api/projects/{project_id}/quality-assets/analyses/{analysis_id}/proposals/{proposal_id}/review — approve or reject a proposal with an optional note.

All identifiers must be validated and records scoped to the requested project and diff.

## Acceptance

- Run against real RuoYi snapshots and a real persisted diff; no mock-only product workflow.
- Analysis records exact base/head snapshot IDs and full Git SHAs.
- Every returned asset/Evidence reference resolves within the selected diff context.
- A changed API/schema produces a grounded risk assessment and test proposal when the provider returns valid output.
- Malformed JSON, invalid enums, invented asset IDs, invented Evidence IDs, prompt injection in source text, oversized output, provider timeout and provider HTTP errors fail safely.
- Missing provider configuration is visible and actionable; no fabricated AI response.
- Proposals remain pending until explicitly reviewed; approval/rejection persists across reload.
- Frontend build/browser checks, backend tests, standard commit verification, and real RuoYi integration acceptance pass.
- The exact accepted commit SHA is independently verified by Claude Code, which remains verification-only.

## Delivery sequence

V3.1 is one complete vertical slice. Backend contracts, provider adapter, context builder, persistence, HTTP API, browser workflow and tests are delivered together in one independently verifiable commit. If implementation discovery shows the slice is too large, split only at a complete user-visible workflow boundary; do not ship a backend-only half as a completed product slice.


## Local provider configuration

The first adapter uses the OpenAI-compatible Chat Completions protocol and standard-library HTTP only:

- `QE_AI_BASE_URL`: provider base URL, for example `https://api.openai.com/v1` or a compatible gateway URL.
- `QE_AI_API_KEY`: API credential. Keep it in the process environment; never commit it or expose it to the browser.
- `QE_AI_MODEL`: model identifier accepted by the configured provider.
- `QE_AI_TIMEOUT_SECONDS`: optional request timeout (5–180 seconds; default 60).
- `QE_AI_ANALYSIS_ROOT`: optional persistent analysis-record directory. Defaults beside the project database under `ai-analyses`.

When these values are absent, the platform reports a visible `provider_not_configured` failure and does not fabricate analysis output.

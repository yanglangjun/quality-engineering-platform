# V3.2 — Test Asset Lifecycle and Proposal Promotion

## Goal
Close the V3.1 AI test-design workflow by promoting only human-approved proposals into the existing P4 test asset model. The feature creates durable, project-scoped scenarios and cases with traceable provenance; it does not execute tests.

## Decisions
- Reuse the existing TestScenario, TestCase, and JsonTestAssetRepository; do not create a parallel asset model.
- Only proposals whose V3.1 status is approved can be promoted.
- Promotion creates a scenario and a case in draft status. Both retain source analysis, proposal, diff, context fingerprint, API/Schema/risk/Evidence refs, and base/head revision SHAs.
- IDs are deterministic from project + analysis + proposal. Retrying a promotion returns the same assets and repairs a partially completed conversion rather than creating duplicates.
- Lifecycle is draft → in_review → approved → retired; in_review may return to draft. Updates require expected_updated_at optimistic concurrency.
- Asset approval is a test-design governance state only. No executor is invoked and no execution result is recorded.

## API
- GET /api/projects/{project_id}/quality-assets/test-assets
- GET /api/projects/{project_id}/quality-assets/test-assets/{scenarios|cases}/{asset_id}
- POST /api/projects/{project_id}/quality-assets/test-assets/analyses/{analysis_id}/proposals/{proposal_id}/convert
- PATCH /api/projects/{project_id}/quality-assets/test-assets/{scenarios|cases}/{asset_id}/status

## Persistence
The existing JSON repository remains the source of truth. New optional provenance fields are backward-compatible with previously persisted P4 records. Storage root: QE_TEST_ASSET_ROOT, defaulting beside the project database under test-assets.

## UI
The quality asset workspace adds a Test Asset Library tab, displays scenarios/cases and provenance, and exposes explicit proposal conversion and lifecycle actions.

## Acceptance focus
1. Pending/rejected proposals cannot be promoted.
2. Approved proposal conversion creates draft scenario + case and preserves all references and provenance.
3. Repeated conversion is idempotent, including recovery after a partial write.
4. Cross-project reads and updates are not found.
5. Invalid lifecycle transitions and stale expected_updated_at are rejected.
6. Old P4 JSON assets load with defaults for new provenance fields.
7. Browser UI clearly distinguishes draft assets from execution; no test is run.

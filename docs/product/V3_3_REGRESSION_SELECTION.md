# V3.3 — Change Impact and Regression Test Selection

## Goal
Produce a traceable regression candidate set from a persisted project Diff, while distinguishing direct changes from downstream impacts.

## Semantics
- `changed_assets` contains only references resolved from `diff.changes`.
- `impacted_assets` contains downstream references resolved from `diff.impacts`, excluding direct changes.
- Candidates may match either direct changes or indirect impacts. The response exposes direct and impacted references separately.
- Coverage gaps are calculated only against direct changed API/Schema references. Indirect impacts are not reported as direct-change coverage gaps.
- Only approved test cases close direct-change coverage gaps.
- Risk matching uses completed analysis records for the exact Diff.
- Candidate selection requires human review. It is not persisted as a plan and does not execute tests.

## API
POST /api/projects/{project_id}/quality-assets/test-assets/regression-selection

Request: `diff_id` and optional `selected_case_ids` (array of strings).

Response: base/head revisions, direct changed assets, separate impacted assets, candidates with matched references and reasons, direct-change coverage gaps, human-review status, and `execution.status=not_started`.

## UI
Revision comparison exposes a regression-selection panel after a successful Diff. Users can inspect direct and indirect associations, coverage gaps, select candidate cases, and confirm the current selection. Confirmation is transient and explicitly reports that it is neither persisted nor executed.

## Safety
- Diff and snapshots must belong to the requested project.
- Exact API/Schema/Risk references are used; no fuzzy name matching.
- Invalid selection types and IDs outside the candidate set are rejected.
- No executor is called and no execution result is written.

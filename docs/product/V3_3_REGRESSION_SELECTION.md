# V3.3 — Change Impact and Regression Test Selection

## Goal
Turn a persisted quality-asset Diff into a traceable, human-reviewed regression candidate set. This feature is deterministic and read-only with respect to test execution.

## Flow
1. Load the project-scoped persisted Diff and its base/head snapshots.
2. Resolve changed and impacted API/Schema/field asset keys to stable API and Schema references.
3. Match existing test cases by API, Schema, and risk references from a completed analysis for this exact Diff.
4. Rank candidates using declared case priority and lifecycle status; expose matched references and selection reasons.
5. Identify changed API/Schema references without an approved test case as coverage gaps.
6. Accept explicit selected_case_ids and return a human_review_required selection. No executor is invoked.

## API
POST /api/projects/{project_id}/quality-assets/test-assets/regression-selection

Request: diff_id (required), selected_case_ids (optional array; empty by default).

Response: base/head revisions, changed asset references, impact keys, candidates, match reasons, coverage gaps, human-review status, and execution.status=not_started.

## Boundaries
- Persisted Diff and snapshots are authoritative; no working-tree inference.
- Exact API/Schema/Risk references are used; no fuzzy name matching.
- Only approved cases count as coverage. Draft/in-review cases may be candidates but do not close gaps.
- Human review is mandatory. No candidate is auto-selected when selected_case_ids is omitted.
- The result is a selection recommendation, not a test run or execution record.
- AI analysis is optional; risk matching is used only when a completed analysis exists for the exact Diff.

## Acceptance focus
1. Diff and snapshots are project-scoped.
2. Changed API paths/methods resolve to stable API refs; Schema/field changes resolve to Schema refs.
3. Candidates expose exact matched refs and reasons.
4. Only approved cases count as coverage; missing coverage is explicit.
5. Selection IDs outside the candidate set are rejected.
6. Empty selection is valid and remains human_review_required.
7. No executor is called and no execution result is written.

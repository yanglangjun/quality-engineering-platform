# P4 — Test Asset Management Specification

**Status:** Initial implementation contract  
**Scope:** reusable scenarios and cases, traceable asset links, review lifecycle, deterministic coverage, JSON persistence  
**Out of scope:** executing tests, run results, AI-generated auto-approval, web UI, requirements management subsystem

## 1. Purpose

P4 turns test design into durable, reusable quality assets. A scenario expresses test intent; one or more cases make that intent concrete through ordered steps and deterministic assertions. Assets link back to discovered APIs, schemas, risks, requirements, and project revisions.

A test asset is a design-time definition. It is not an execution record and cannot claim PASS/FAIL.

## 2. Domain records

### TestScenario

Required identity and context: scenario_id, project_id, name, objective; API, schema, risk, requirement, and revision references; tags, description, status, created_at, updated_at.

Scenario lifecycle: draft → in_review → approved → retired. Approval is a human review decision. The initial model validates allowed status values but does not implement authorization.

### TestCase

Required identity and context: case_id, project_id, scenario_id, name, objective; ordered TestStep records; TestAssertion records; API, schema, risk, requirement, and revision references; tags, priority, preconditions, test data, status, timestamps.

A case must contain at least one step. Step IDs/order and assertion IDs are unique within the case. An approved case must contain at least one assertion. Assertions define an expected condition; they are not assertion results.

Step kinds are declarative: http_request, setup, teardown, assertion, custom. Executor-specific interpretation is deferred to P5 profiles/adapters.

## 3. Traceability and coverage

References use stable quality-asset keys/refs produced by discovery and versioning. API refs use the D3 API identity form (for example, `api:ruoyi:GET:/system/user/{id}`); schema refs use the D3 schema identity form (for example, `schema:ruoyi:com.example.User`). Revision refs should use immutable commit identifiers (full Git SHA) when referring to Git revisions. Risk and requirement refs remain caller-defined stable identifiers.

P4 stores references as opaque strings and normalizes them for deterministic comparison. It does not currently resolve every reference against a D3 snapshot or reject a reference merely because the referenced snapshot is not available to the repository. A future validation service may perform snapshot-aware existence and project-consistency checks. P4 does not duplicate API/DTO source facts.

Coverage analysis is deterministic and only counts approved scenarios and approved cases whose parent scenario is also approved. It reports covered/uncovered API, schema, and risk refs, with explicit gaps. Required target sets are supplied by the caller; this phase does not infer risk severity or claim complete system coverage.

## 4. Persistence

The initial repository stores one JSON document per scenario/case under .workspace/test-assets/. Each document includes format version 1. Writes use a temporary sibling file and atomic replace. Reads reject unsupported format versions.

IDs are stable caller-supplied identities, restricted to 1–128 ASCII letters, digits, dots, underscores, or hyphens, beginning with a letter or digit. Path separators, absolute paths, and traversal components are rejected at model and repository boundaries; resolved paths are checked to remain directly inside the appropriate asset directory. Creation rejects duplicate IDs by default. Updates require the exact prior updated_at value as an optimistic concurrency guard, and the replacement asset must carry an updated_at strictly later than the stored version. A matching old guard alone is insufficient if the version timestamp does not advance. The repository also takes a persistent per-asset operating-system file lock around the complete read/check/write transaction, so cooperating threads and processes cannot both pass the same stale guard; the temporary-file plus atomic-replace sequence remains inside that lock. Lock files are intentionally retained to avoid inode-splitting races. This local file-lock contract assumes a filesystem that provides the platform locking semantics; a future database repository should implement the same compare-and-update behavior transactionally.

## 5. Boundaries with P5

P4 owns test intent, steps, assertions, asset links, review status, and coverage. P5 owns run creation, scheduling, executors, process lifecycle, test execution, result parsing, and persisted outcomes.

Do not add execution status, actual values, assertion results, logs, JUnit XML, or runner configuration to TestCase. Those belong to P5 execution/result records.

## 6. Acceptance

- Scenarios and cases validate required identity, lifecycle, unique step/assertion identities, and approved-case assertions.
- JSON persistence round-trips nested steps/assertions and timestamps.
- Unsafe/path-like IDs are rejected and all resolved storage paths remain inside the asset directory.
- Duplicate creation is rejected; updates require a matching prior timestamp and a strictly advancing updated_at.
- Domain classes imported into pytest modules do not generate collection warnings.
- Coverage is deterministic, project-scoped, and excludes unapproved assets.
- API/schema/risk/revision references remain traceable without copying discovery facts.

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

References use stable quality-asset keys/refs produced by discovery and versioning. Revision refs use immutable revision identifiers where available. P4 does not duplicate API/DTO source facts.

Coverage analysis is deterministic and only counts approved scenarios and approved cases whose parent scenario is also approved. It reports covered/uncovered API, schema, and risk refs, with explicit gaps. Required target sets are supplied by the caller; this phase does not infer risk severity or claim complete system coverage.

## 4. Persistence

The initial repository stores one JSON document per scenario/case under .workspace/test-assets/. Each document includes format version 1. Writes use a temporary sibling file and atomic replace. Reads reject unsupported format versions.

IDs are stable caller-supplied identities. Creation rejects duplicate IDs by default. Updates require the exact prior updated_at value as an optimistic concurrency guard, preventing silent lost updates. The repository is a local implementation boundary; database storage can be introduced later without changing domain semantics.

## 5. Boundaries with P5

P4 owns test intent, steps, assertions, asset links, review status, and coverage. P5 owns run creation, scheduling, executors, process lifecycle, test execution, result parsing, and persisted outcomes.

Do not add execution status, actual values, assertion results, logs, JUnit XML, or runner configuration to TestCase. Those belong to P5 execution/result records.

## 6. Acceptance

- Scenarios and cases validate required identity, lifecycle, unique step/assertion identities, and approved-case assertions.
- JSON persistence round-trips nested steps/assertions and timestamps.
- Duplicate creation is rejected; updates require optimistic concurrency.
- Coverage is deterministic, project-scoped, and excludes unapproved assets.
- API/schema/risk/revision references remain traceable without copying discovery facts.

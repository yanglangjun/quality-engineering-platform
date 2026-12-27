# Product Roadmap

## Direction

Deliver an AI-driven software quality engineering platform in small, verifiable stages. Quality assets and traceability come first; AI analysis follows reliable context; platform-managed execution and persistence form the verification loop.

The stages describe capability dependencies, not fixed calendar promises. Implementation may overlap only where dependencies are clear.

## P0 — Quality asset discovery

**Goal:** establish source-backed quality facts for Java Spring Boot projects.

- Spring MVC API discovery (implemented baseline).
- DTO/object schema discovery.
- Inherited DTO fields and reusable type references.
- Bean Validation constraints and Jackson serialization/deserialization rules.
- Source Evidence for extracted facts.
- Deterministic IDs, warnings, and explicit unknowns.

**Acceptance:** scan the RuoYi fixture and compare APIs, DTOs, inherited fields, validation/serialization metadata, and evidence against a reviewed baseline.

## P1 — Asset relationships

**Goal:** understand how API operations use schemas.

- Request and response schema references.
- API parameter/body binding relationships.
- Reused DTO relationships and nested object references.
- Relationship evidence and confidence.

**Acceptance:** navigate from an API operation to its request/response schemas and back, with source-backed relationships.

## P2 — Revisioned assets and change impact

**Goal:** explain how quality assets change between project revisions.

- Project revision identity and immutable discovery snapshots.
- API and schema additions, removals, and modifications.
- Stable asset identity across revisions.
- Change classification and affected-asset relationships.
- Initial deterministic impact analysis.

**Acceptance:** compare two RuoYi revisions and produce reproducible asset diffs and affected API/schema lists.

## P3 — AI quality engineer

**Goal:** use AI against trusted, scoped quality context.

- Provider-neutral model interface.
- Quality context assembly with revision and evidence references.
- Risk analysis and test scenario proposals.
- Structured output schemas, validation, provenance, and human review.
- Safe handling of untrusted source and model output.

**Acceptance:** AI proposals reference actual project assets and evidence, pass schema validation, and remain proposals until reviewed.

## P4 — Test asset management

**Goal:** make test design persistent and reusable.

- TestScenario and TestCase models.
- Links to API assets, schemas, revisions, risks, and requirements where available.
- Coverage mapping and uncovered-risk detection.
- Review status and test asset lifecycle.

**Acceptance:** a reviewed test case can be traced to the API/schema/revision/risk it covers.

## P5 — Platform-managed verification execution

**Goal:** execute tests for connected systems under test inside the platform and persist authoritative outcomes.

- Verification run/task lifecycle and execution plan.
- Native and Docker-isolated execution, with bounded resources and timeouts.
- Executor contract; CI-triggered and AI-assisted integrations may be added through adapters.
- Capture stdout/stderr, exit status, timing, environment metadata, and artifacts.
- Parse JUnit XML and other explicitly supported machine-readable formats.
- Persist run, execution, per-case result, report, finding, and artifact records.
- Distinguish PASS, FAIL, ERROR, SKIPPED, and UNKNOWN.
- AI-assisted failure diagnosis linked to immutable execution evidence.

**Acceptance:** a user launches a run in the platform; the platform executes the selected test suite, validates and stores structured results, and makes the report and evidence retrievable. An AI narrative or imported Markdown file alone cannot satisfy this criterion.

## P6 — Quality governance and integration

**Goal:** turn verification history into continuous quality control.

- Deterministic quality gates and configurable policies.
- Quality history, trends, and revision comparisons.
- Finding lifecycle and audit trail.
- CI/CD integration and status reporting.
- Additional languages/frameworks and executor adapters based on demand.

**Acceptance:** quality gates use persisted, validated results and can report a traceable decision for a project revision.

## Cross-cutting requirements

- Project and revision identity on all relevant records.
- Evidence provenance and schema versioning.
- Least-privilege, isolated execution and secret handling.
- Observability, actionable errors, and reproducible tests.
- No AI-generated result may bypass platform validation.
- Keep the initial product focused; defer complex web UI and distributed execution until required by a working workflow.

## Current status

- Implemented: API discovery core and initial Java Spring MVC route scanner.
- In progress: quality asset discovery, beginning with DTO/schema scanning.
- Planned: asset relationships, revisioning, AI workflows, test assets, platform execution, and governance.

See [Platform Architecture](architecture/PLATFORM_ARCHITECTURE.md), [Quality Execution Architecture](architecture/QUALITY_EXECUTION_ARCHITECTURE.md), and [AI Quality Engineer](architecture/AI_QUALITY_ENGINEER.md).

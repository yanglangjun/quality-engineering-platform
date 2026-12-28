# Product Roadmap

## Direction

Deliver an AI-driven software quality engineering platform in verifiable stages. Quality assets and traceability come first; AI analysis follows reliable context; platform-managed execution and persistence form the verification loop. The longer-term direction is evidence-driven defect diagnosis and repair collaboration, not merely test failure reporting.

The stages describe capability dependencies, not fixed calendar promises. Implementation may overlap only where dependencies are clear.

## P0 — Quality asset discovery

**Status: implemented and verified.**

- Spring MVC API discovery.
- Java DTO/object schema discovery.
- Inherited DTO fields and reusable type references.
- Bean Validation constraints and Jackson serialization/deserialization rules.
- Source Evidence, deterministic scan output, warnings, and explicit unknowns.

## P1 — Asset relationships

**Status: implemented and verified.**

- Request and response schema references.
- API parameter/body binding relationships.
- Reused DTO relationships and nested object references.
- Relationship Evidence and ambiguity diagnostics.

## P2 — Revisioned assets and change impact

**Status: implemented and verified.**

- Project revision identity and immutable discovery snapshots.
- API and schema additions, removals, and modifications.
- Stable asset identity separated from semantic fingerprints.
- Structured field-level changes and before/after Evidence.
- Deterministic impact analysis across before/after relationship graphs.

## P3 — AI quality engineer

**Status: planned; not part of the current implementation baseline.**

- Provider-neutral model interface.
- Quality context assembly with revision and Evidence references.
- Risk analysis and test scenario proposals.
- Structured output schemas, validation, provenance, and human review.
- Safe handling of untrusted source and model output.

**Acceptance:** AI proposals reference actual project assets and Evidence, pass schema validation, and remain proposals until reviewed.

## P4 — Test asset management

**Status: initial implementation committed; validation and refinement in progress.**

- TestScenario and TestCase domain models.
- Declarative ordered test steps and deterministic assertion definitions.
- Links to API assets, schemas, risks, requirements, and project revisions.
- Review lifecycle: draft, in_review, approved, retired.
- JSON persistence with format versioning, atomic writes, and optimistic concurrency checks.
- Deterministic API/schema/risk coverage mapping and uncovered-target reporting.

**Acceptance:** a reviewed test case can be traced to the API/schema/revision/risk it covers; approved assets alone contribute to coverage; persisted assets round-trip without losing structure.

## P5 — Platform-managed verification execution

**Status: planned; next major capability after P4 validation.**

- Verification run/task lifecycle and execution plan.
- Native and Docker-isolated execution, with bounded resources and timeouts.
- Executor contract; CI-triggered and AI-assisted integrations may be added through adapters.
- Capture stdout/stderr, exit status, timing, environment metadata, and artifacts.
- Parse JUnit XML and other explicitly supported machine-readable formats.
- Persist run, execution, per-case result, report, finding, and artifact records.
- Distinguish PASS, FAIL, ERROR, SKIPPED, and UNKNOWN.
- Capture first-party diagnostic Evidence such as request/response details, failed assertions, exception stack traces, correlated logs, execution revision, and environment metadata.
- Keep diagnostic collection useful without requiring changes to the application source or mandatory runtime agents.

**Acceptance:** a user launches a run in the platform; the platform executes the selected test suite, validates and stores structured results, and makes the report and Evidence retrievable. An AI narrative or imported Markdown file alone cannot satisfy this criterion.

## P6 — Quality governance and integration

**Status: planned.**

- Deterministic quality gates and configurable policies.
- Quality history, trends, and revision comparisons.
- Finding lifecycle and audit trail.
- CI/CD integration and status reporting.
- Optional runtime diagnostic ingestion through a vendor-neutral Evidence adapter, prioritizing OpenTelemetry/OTLP.
- Optional vendor-specific adapters, such as Alibaba Cloud ARMS, when supported by concrete user demand.
- Evidence correlation across API/DTO/source facts, test results, logs, traces, and runtime exceptions.
- Structured repair tasks containing confirmed facts, code/API location clues, root-cause hypotheses with confidence, fix suggestions, and acceptance criteria.
- Link repair tasks to fix commits and platform-managed regression verification; close or reopen findings based on verified outcomes.
- Additional languages/frameworks and executor adapters based on demand.

**Acceptance:** quality gates use persisted, validated results and can report a traceable decision for a project revision. A supported failure workflow can produce an evidence-backed, reviewable repair task and associate a fix with regression results.

## Cross-cutting requirements

- Project and revision identity on all relevant records.
- Evidence provenance and schema versioning.
- Separate confirmed facts from diagnostic clues, hypotheses, and recommendations.
- Least-privilege, isolated execution and secret handling.
- Observability, actionable errors, and reproducible tests.
- No AI-generated result may bypass platform validation.
- Prefer open, vendor-neutral integration contracts; avoid mandatory coupling to a single observability vendor.
- Keep the initial product focused; defer complex web UI and distributed execution until required by a working workflow.

## Current implementation baseline

- P0 discovery, P1 relationships, and P2 versioning/diff are implemented and frozen.
- P4 initial domain models, persistence, and coverage analysis are committed; local read-only verification is pending.
- P3 AI workflows and P5 platform-managed execution remain planned. P5 will begin with a single-host local/Docker execution model, not a distributed runtime fleet.
- OpenTelemetry/OTLP ingestion, ARMS integration, automated repair-task generation, and fix-to-regression traceability are future capabilities; they do not expand the current P4 implementation scope.

See [Platform Architecture](architecture/PLATFORM_ARCHITECTURE.md), [Quality Execution Architecture](architecture/QUALITY_EXECUTION_ARCHITECTURE.md), and [AI Quality Engineer](architecture/AI_QUALITY_ENGINEER.md).

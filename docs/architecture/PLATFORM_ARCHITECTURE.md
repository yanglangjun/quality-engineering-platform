# Platform Architecture

## Role of this document

This document describes the current engineering boundaries. The long-term product and eight-layer logical architecture are defined in [Autonomous Quality Engineering Architecture](AUTONOMOUS_QUALITY_ENGINEERING_ARCHITECTURE.md). Current and target persistence design is defined in [Quality Domain and Data Architecture](QUALITY_DOMAIN_AND_DATA_ARCHITECTURE.md).

## Current product loop

Project/revision → source discovery → quality assets and relationships → immutable snapshots → deterministic diff/impact → AI-assisted risk/test proposals → reviewed test assets → regression planning → platform-managed execution → parsed results/evidence → quality gates, findings and repair traceability.

## Current modular-monolith boundaries

The Python backend is a modular monolith under backend/quality-engine/src/api_discovery/:

- projects: project registry and Git project operations.
- adapters/java: Java Spring MVC controller and DTO scanning.
- discovery: schema inheritance and API/schema relationship discovery.
- models: canonical API/schema/evidence/relationship value objects.
- versioning and diff: revision-bound snapshots, fingerprints, diffs and impact paths.
- quality_assets: discovery application service and snapshot repository integration.
- ai_analysis: provider adapter, context assembly, structured output validation and proposal review.
- test_assets: TestScenario/TestCase, coverage, regression selection and RegressionPlan.
- execution: LocalProcess/Docker executors and resource ownership/recovery adapters.
- verification: tasks, runs, parsing, result persistence, quality gates, findings, repair and feedback services.
- web: dependency-free Python HTTP server and static HTML/JavaScript client.
- cli: read-only CI quality-gate status consumer.

These are package boundaries, not separate deployable services.

## Authority boundaries

| Concern | Authority |
|---|---|
| Source extraction | Scanner plus source Evidence |
| Snapshot identity and revision | Platform Git/revision handling |
| Diff and impact facts | Deterministic platform logic |
| Risk interpretation and test proposals | AI-assisted, schema-validated and reviewable |
| Test definition approval | Test-asset lifecycle and authorized human action |
| Process/executor observations | Executor and platform resource records |
| Test case outcomes | Validated result parser and persisted result records |
| Quality gate | Deterministic policy over complete persisted evidence |
| Finding/repair workflow | Platform lifecycle records and append-only events |
| Release/risk acceptance | Authorized human decision |

A process exit code is not a test outcome. An Agent's statement that tests passed is not evidence. A quality gate must evaluate reconciled case results and report integrity.

## Current deployment shape

- Local single-service operation is the current deployment model.
- The Web server is a dependency-free Python HTTP server; the UI is static HTML/JavaScript served by that process.
- Docker is an execution isolation mechanism; local process execution is limited to trusted commands.
- Git and LLM providers are accessed through backend code/adapters.
- Durable JSON/file storage and executor recovery currently assume a single host and supported local filesystem semantics.

## Future deployment constraints

Target modes include CLI, CI integration, independent platform service, SaaS, private deployment and hybrid customer-owned runners. These are future options, not current product claims.

CI products are adapters/entry points rather than platform dependencies. SaaS is optional deployment topology. PostgreSQL alone does not imply multi-host execution, tenant isolation or enterprise RBAC.

## Engineering rules

- Keep deterministic quality facts separate from AI inference.
- Keep provider SDK/configuration behind adapters.
- Keep source checkouts and artifact bytes outside relational storage by default.
- Preserve evidence, provenance, schema versions and immutable historical decisions.
- Introduce abstractions when a real capability requires them; avoid empty future packages.
- Prefer a modular monolith until scale, security and operational evidence justify service extraction.

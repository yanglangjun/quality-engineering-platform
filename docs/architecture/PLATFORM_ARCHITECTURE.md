# Platform Architecture

## Product model

The platform maintains a traceable model of software quality and uses it to drive verification. Its core loop is:

`Project/revision → discovery → quality assets → relationships → change impact → AI-assisted risk and test design → reviewed test assets → platform execution → validated results/evidence → governance`

The architecture is organized around durable quality facts and explicit responsibilities, not around a particular AI agent.

## Logical layers

### 1. Project and revision management
Identifies connected projects, source locations, credentials references, branches, immutable revisions, and discovery snapshots. Secrets are referenced through secure configuration and never embedded in asset records.

### 2. Quality asset layer
Stores API assets, DTO/object schemas, constraints, API-schema relationships, test scenarios/cases, findings, and evidence. Assets are revision-aware and reusable; relationships are explicit and traceable.

### 3. Change and impact analysis
Compares immutable snapshots, classifies added/removed/modified assets, and traverses known relationships to identify potentially affected APIs and tests. Deterministic diff facts are separated from inferred risk.

### 4. AI quality engineering
Assembles scoped quality context and invokes replaceable AI providers for risk analysis, test design, and failure diagnosis. Outputs are schema-validated, attributed, linked to context/evidence, and reviewable.

### 5. Verification orchestration and execution
Creates verification runs, selects approved test assets, schedules executions, and delegates work to the platform's native or isolated execution infrastructure. The platform owns task lifecycle, timeout/cancellation, output collection, and result ingestion.

The native execution engine is the core product capability. Docker provides isolation for untrusted or project-specific test workloads. CI-triggered execution and external AI-assisted actions integrate through adapters; they are not peers that displace platform ownership of formal verification records.

### 6. Result, evidence, and governance
Persists run and case-level outcomes, structured reports, findings, logs, machine-readable reports, and artifacts. Quality gates consume validated persisted results. History and audit link decisions to revisions and evidence.

## Authority boundaries

| Concern | Authority |
|---|---|
| Source facts and extraction | Discovery subsystem plus source Evidence |
| Revision diff | Deterministic platform comparison |
| Risk interpretation and test proposals | AI-assisted, with validation and human review |
| Test execution status | Execution engine and result parsers |
| Quality gate decision | Deterministic platform policy over persisted records |
| Release/risk acceptance | Authorized human decision |

An AI model must never self-report a test as passed. An imported report may be accepted only through a parser with provenance and trust classification; it does not become equivalent to a platform-originated execution unless its origin and integrity are established.

## Initial deployment shape

Start with a modular monolith and clear Python package boundaries. A CLI/API-first interface is acceptable. PostgreSQL is the planned durable store; object/file storage is planned for larger artifacts. Docker is the first isolation mechanism. Avoid microservices, distributed worker fleets, and complex web UI until usage justifies them.

## Core module boundaries

- `projects`: project and revision identity.
- `discovery`: source adapters and canonical quality assets.
- `assets`: asset relationships, snapshots, and persistence.
- `analysis`: deterministic diff and impact analysis.
- `ai`: provider abstraction, context assembly, output validation, review state.
- `test_assets`: scenarios, cases, and coverage relationships.
- `execution`: run lifecycle, scheduling, executor contract, isolation, cancellation.
- `results`: parsers, structured outcomes, reports, artifacts.
- `governance`: findings, gates, history, audit.

These are logical boundaries, not a requirement to create empty packages now. Introduce modules when their first working capability is implemented.

## Cross-cutting concerns

- Revision and schema version provenance.
- Authorization and secret isolation.
- Untrusted source, AI output, and test workload handling.
- Time/resource limits, least privilege, and network/file-system restrictions for execution.
- Structured logs, reproducibility, and actionable errors.
- Deterministic tests for all authoritative state transitions.

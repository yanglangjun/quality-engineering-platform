# Product Capability Roadmap

> **Historical capability/roadmap snapshot.** The PostgreSQL and frontend stage statements below reflect an earlier baseline and are superseded by the integrated implementation roadmap, [ADR-004](architecture/ADR-004-no-historical-data-migration.md), and [Persistence Architecture](architecture/PERSISTENCE_ARCHITECTURE.md). Do not use this file to plan historical-data migration or infer current implementation status.

## Purpose and status vocabulary

This document tracks the platform's **functional capability roadmap** (P0–P6). It is distinct from the four-stage engineering upgrade plan in [Engineering Upgrade Roadmap](ENGINEERING_UPGRADE_ROADMAP.md).

Use the following independent dimensions; do not model them as a single linear state machine:

| Dimension | Values | Meaning |
|---|---|---|
| Planning | Planned / Specified | Direction agreed; behavioral contract may exist |
| Implementation | Not Implemented / Partial / Implemented | Actual source/domain/service state |
| Exposure | Not Exposed / API or CLI Exposed / Web Partial / Web Connected | Real entry points and workflow completeness |
| CI evidence | Not Verified / CI Verified (SHA + scope) | Automated checks that actually ran for an exact SHA |
| Independent evidence | Not Accepted / Independently Accepted (SHA + scope) | Read-only independent verification for an exact SHA |
| Productization | Not Productized / Partial / Productized | Complete intended-user workflow with operational, security and acceptance evidence |

These dimensions are independent. A backend service can be implemented and CI-verified while no Web workflow exists. A previously productized workflow can have a newer change awaiting verification. Record exact SHA, scope and evidence date. See [Implementation Baseline](IMPLEMENTATION_BASELINE.md) for the capability inventory and evidence boundaries.

## P0 — Source-backed quality asset discovery

**Status: Implemented.** The Java Spring MVC Controller scanner and Java DTO scanner are present. They extract API routes, DTO fields, inheritance/type references, validation and Jackson metadata, and source Evidence using Tree-sitter without building or executing the target project.

## P1 — API/schema relationship discovery

**Status: Implemented.** D2 relationship discovery resolves API request/response and parameter bindings, DTO references, nested relationships, and Evidence/ambiguity diagnostics. The effective inherited schema projection is implemented.

## P2 — Revisioned assets and change impact

**Status: Implemented.** Project revisions, immutable quality snapshots, stable asset identity, semantic fingerprints, structured asset diffs, and deterministic relationship-based impact analysis are implemented. The browser workspace exposes snapshot history and revision comparison.

## P3 — AI quality engineer

**Status: Implemented; Web workflow connected.** The AI analysis service and browser workflow support quality-context analysis, risk assessments, structured test proposals, proposal review, and conversion of approved proposals into test assets. Provider/model behavior and proposal validation remain subject to the documented contracts. Do not describe AI output as an execution result.

## P4 — Test asset management

**Status: Backend implemented; Web workflow partial.** TestScenario/TestCase models, declarative steps/assertions, lifecycle transitions, JSON persistence, optimistic concurrency, and deterministic coverage analysis exist. The current Web UI exposes test asset listing and some state transitions, but it is not a complete authoring/CRUD and review workbench.

Historical independent acceptance at `fd2bea29110b039d06694151156e9987955646f1` reported 68 tests passed. That evidence applies to that commit and scope, not automatically to later changes.

## P5 — Platform-managed verification execution

**Status: Execution foundation and result pipeline implemented; Web workflow incomplete.**

- **P5.1:** LocalProcessExecutor and the executor contract are implemented. It is a trusted-command executor, not a sandbox.
- **P5.2:** DockerExecutor isolation controls are implemented, including non-root execution, restricted capabilities, no-new-privileges, read-only root filesystem, bounded resources, workspace-only mount, network restrictions, timeout/cancellation, and cleanup reconciliation.
- **P5.3.1:** VerificationRun, ExecutionRecord, TestCaseResult, TestReport, and ArtifactRecord domain/persistence foundations are implemented.
- **P5.3.2:** Approved-case workload compilation, controlled HTTP test execution, platform dispatch, and secret/path protections are implemented.
- **P5.3.3:** JUnit parsing and result reconciliation are implemented with bounded parsing and security checks.
- **P5.3.4:** Real RuoYi success/failure/transport-error execution and persisted result retrieval have prior end-to-end acceptance evidence. Later hardening commits require exact-SHA verification; the current main CI is green, but the latest independent acceptance report is not established by this baseline review.

**Web gap:** the UI exposes execution task list/detail fragments, but execution launch is disabled and the corresponding server route reports `execution_unavailable`. A complete VerificationRun → TestCaseResult → TestReport → Artifact browser workflow is not yet productized.

## P6 — Quality governance and repair traceability

**Status: Backend/service layer implemented; not exposed as a complete Web product workflow.**

Implemented service/domain areas include:
- Quality gate evaluation and persisted policy-versioned decisions.
- Quality history and revision feedback summaries.
- Finding lifecycle and append-only audit events.
- RepairTask lifecycle, fix-commit links, and regression verification traceability.
- Repair operations analytics and feedback summaries.
- Provider-neutral CI quality-gate status contract and read-only CLI adapter.

P6 service/model implementation does not imply that corresponding Web API routes, pages, or end-user workflows exist. The current Web UI does not expose the full quality gate, Finding, RepairTask, Fix Commit, feedback, and operations-analysis workflows.

## Cross-cutting and future capabilities

- **CI/observability integrations:** provider-neutral contracts and CLI consumption exist in part; broader integrations and operational settings remain future product work.
- **Defect-to-regression learning loop:** an adopted architecture and engineering practice, not a completed defect-management subsystem. See [Defect-to-Regression Architecture](development/DEFECT_TO_REGRESSION_ARCHITECTURE.md).
- **PostgreSQL:** foundation and Project Registry persistence have since been established; the remaining persistence model is rebuilt from an empty business database. Historical SQLite/JSON/JSONL records are not imported.
- **React frontend:** a root-level React + TypeScript + Vite scaffold has since been established. Follow the integrated implementation roadmap for current delivery status.

## Long-term autonomous growth roadmap

5. **Quality Experience System — Planned:** capture normalized, evidence-backed experience from quality work, agents, tools, execution and human feedback.
6. **Quality Knowledge System — Planned:** extract, validate, scope, version, publish, retrieve and monitor reusable engineering knowledge.
7. **Quality Intelligence System — Planned:** independently evaluate agents, tests, tools, RCA, knowledge and strategy experiments.
8. **Self-Evolving Quality Engineering — Planned:** enable governed strategy optimization, canary rollout, promotion and rollback under permission, policy, budget and audit controls.

These are long-term plans, not current implementations. A run is not automatically knowledge; Agent self-report is not independent evaluation; strategy optimization cannot change deterministic quality facts or gate decisions.

## Current engineering sequence

This was the former stage sequence and is retained as historical context only. The active sequence and exact exit gates are maintained in [Integrated Architecture Implementation Roadmap](architecture/IMPLEMENTATION_ROADMAP_AND_DOMAIN_DECISIONS.md).

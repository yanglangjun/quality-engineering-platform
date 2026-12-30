# Autonomous Quality Engineering Architecture

## 1. Product identity

**Autonomous Quality Engineering System (AQES)** is a continuously improving software quality engineering system built on a deterministic quality engine, with AI agents as bounded planning/execution collaborators, evidence-backed knowledge accumulation and independently evaluated strategy optimization, governed by human authorization.

Its growth direction combines knowledge-driven reuse and strategy optimization. Retrieval-only RAG is insufficient; prompt tuning without independent outcome evaluation is also insufficient.

## 2. Three core domain systems

### Quality Engineering System

Owns project/revision identity, source scanning, quality-asset discovery, snapshots/diffs, impact analysis, test design assets, regression selection, execution tasks, runs, result parsing, reports/evidence, Findings, RepairTasks, fix/regression traceability and quality gates.

The deterministic engine owns mechanically established facts: source revision, scanner output, diff, selected cases, executor observations, parsed outcomes, evidence integrity and policy decisions. AI may plan, explain, diagnose and propose, but must not fabricate facts, change persisted test outcomes, rewrite historical evidence or bypass gates.

### Quality Knowledge System

Manages reusable engineering knowledge in these categories: Project Knowledge, Framework Knowledge, Testing Patterns, Defect Patterns, Execution Experience and Quality Practices.

Lifecycle: Observed Experience → Candidate Knowledge → Validated Knowledge → Published Knowledge → Monitored Knowledge.

A run, log or AI response is experience, not automatically knowledge. Promotion requires source evidence, applicability scope, provenance, validation, confidence, version and approval/policy attribution. Knowledge supports revision, downgrade, deprecation and historical traceability. Usage records identify the consuming project/task/strategy/version and subsequent outcome.

Knowledge scopes:
- Project-private: restricted to the project and its authorized scope.
- Shared engineering knowledge: cross-project reuse only after authorization, sensitive-data removal and validation.
- Platform meta-knowledge: experience about platform agents, tools, workflows and strategies.

No tenant-private source, business rule, defect or execution record is shared across organizations by default.

### Quality Intelligence System

Independently evaluates Agent runs, test planning/selection, tool choice/invocation, RCA, knowledge validity/reuse and strategy effectiveness. It manages strategy definitions/versions, controlled experiments, comparison, recommendations, rollout, promotion and rollback.

Evaluation distinguishes Agent self-report, deterministic engine evidence, and human/independent corroboration. Metrics may include test validity, confirmed defect discovery, risk coverage, redundancy, task success, RCA accuracy, elapsed time, model/tool cost, human intervention and knowledge reuse. No single metric is sufficient; an Agent cannot prove its own quality by declaring success.

Learning never owns quality-gate adjudication.

## 3. Eight-layer logical architecture

These are logical responsibilities within a modular monolith initially, not eight required microservices.

| Layer | Responsibility | Components |
|---|---|---|
| 1. Access and interaction | Human/automation entry points | Web Console, CLI, Platform API; future GitHub App, GitHub Actions, GitLab CI |
| 2. Autonomous decision and orchestration | Bounded planning and resumable work | Quality Orchestrator, Agent Runtime, Planner, Task Scheduler, Checkpoint, Execution State |
| 3. Deterministic quality engine | Establish facts and enforce quality policy | Scanner, Asset Discovery, Snapshot, Diff, Impact Analysis, Test Executor, Result Evaluator, Quality Gate |
| 4. Knowledge and experience | Capture, qualify, retrieve and govern | Quality Experience, Knowledge Repository, Pattern Library, Defect Catalog, Knowledge Retrieval |
| 5. Learning and strategy optimization | Evaluate and improve strategies | Evaluation Engine, Feedback Analysis, Strategy Management, Experiment, Strategy Promotion |
| 6. Data and persistence | Durable records, payloads and evidence references | PostgreSQL, selective JSONB, optional pgvector, file/object storage, events/audit |
| 7. Execution and integration | Isolated execution and replaceable dependencies | Docker Sandbox, Git Adapter, CI Adapter, Test Environment, LLM Provider, External Tools, Runner |
| 8. Security and governance | Access, safety, budget and observability | Tenant/Project Isolation, Permission, Approval, Policy, Audit, Cost Control, Observability |

Dependency rules: access surfaces call application services; orchestration cannot manufacture deterministic results; the quality engine emits versioned facts/evidence; knowledge derives from qualified experience; intelligence evaluates independently; execution adapters are replaceable; governance applies across every layer.

## 4. Deployment evolution

Target options: local standalone, CLI, GitHub Actions/GitLab CI integration, standalone platform service, hosted SaaS, enterprise private deployment, and hybrid control plane with customer-owned runners.

CI is an integration mechanism, not a platform dependency. SaaS is an optional deployment mode, not a runtime prerequisite. Customer-owned runners may execute inside customer networks while the control plane retains only authorized task, policy and evidence metadata.

## 5. Architecture principles

1. Separate deterministic quality facts from AI decisions.
2. Bind AI judgments to traceable authorized evidence.
3. Separate quality facts from Agent self-reports.
4. Separate observed experience from validated/published knowledge.
5. Separate knowledge content from executable strategy.
6. Version knowledge, prompts, policies and strategies.
7. Separate learning/evaluation from quality-gate adjudication.
8. Constrain autonomous actions by identity, permission, approval, policy, budget and audit.
9. Isolate project-private knowledge from cross-project shared knowledge.
10. Keep core platform capabilities independent of GitHub, GitLab and cloud vendors.
11. Prefer a modular monolith until scale/operations justify service extraction.
12. Prefer reproducible, measurable and reversible improvements over unsupported claims of self-evolution.

## 6. Current implementation versus target

Current code implements meaningful parts of Quality Engineering: project registration, Java API/DTO discovery, relationships, snapshots/diffs, AI risk/test proposals, test assets, regression plans, execution/result foundations, quality gates, findings and repair traceability.

Current gaps include incomplete Web authoring, execution/results and P6 governance/repair workflows. The frontend is the Python-served HTML/JavaScript application.

The repository does not implement a general Agent Runtime/Orchestrator, Quality Experience subsystem, governed Knowledge Repository, Quality Intelligence evaluation/experiment platform, automated strategy promotion, SaaS tenancy, GitHub App or GitLab adapter. These remain future directions.

See [Implementation Baseline](../IMPLEMENTATION_BASELINE.md), [Quality Domain and Data Architecture](QUALITY_DOMAIN_AND_DATA_ARCHITECTURE.md), and [Engineering Upgrade Roadmap](../ENGINEERING_UPGRADE_ROADMAP.md).

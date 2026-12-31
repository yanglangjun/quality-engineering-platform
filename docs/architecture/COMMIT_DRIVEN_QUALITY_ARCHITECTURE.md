# Commit-Driven Quality Engineering Architecture

- Status: Target architecture; implementation is incremental
- Date: 2026-12-31
- Related product definition: [Commit-Driven Quality Engineering](../product/PRODUCT_DIRECTION_SYSTEM_AND_ACCEPTANCE_TESTING.md)
- Environment governance: [ADR-002 Stable QEP and Persistent Per-Repository Test Sandboxes](../decisions/ADR-002-stable-and-sandbox-environments.md)

## 1. Purpose

This document translates QEP's product direction into domain boundaries, runtime architecture, evidence contracts, security constraints and an incremental implementation path.

The target is an **evidence-centered, commit-driven quality engineering platform** with two first-class testing domains:
- System Testing: technical verification, issue discovery and diagnostic evidence.
- Acceptance Testing: Feature-level verification against explicit acceptance criteria.

The architecture is a target, not a claim that the current repository already implements these domains or the proposed distributed execution model.

## 2. Architectural decisions

1. Commit is the immutable change trigger and traceability unit; it is not assumed to equal one complete Feature.
2. Feature is the functional acceptance unit and may span multiple Commits.
3. AcceptanceCriterion is the explicit condition to be satisfied; TestScenario is an executable verification path.
4. System Testing and Acceptance Testing are separate domain workflows that share execution and evidence infrastructure.
5. Test purpose—not protocol or tool—determines whether an execution contributes to System Testing, Acceptance Testing or both.
6. Deterministic collectors and parsers establish observations and outcomes; AI interprets, plans and diagnoses within evidence boundaries.
7. Runtime interaction collection is scenario-scoped. QEP does not require exhaustive API discovery or source scanning.
8. Source analysis, HTTP, database, messaging, logs, traces, unit tests and external tools are replaceable evidence/execution adapters.
9. Stable QEP, test sandboxes and execution resources remain isolated under ADR-002.
10. Begin as a modular monolith with independent application entry points/interfaces where useful. Do not split into microservices before operational need is demonstrated.

## 3. Domain model

### 3.1 Core identity and planning entities

| Entity | Responsibility | Key invariants |
|---|---|---|
| Project | Quality scope and repository ownership | Has an explicit repository identity and policy scope |
| CommitRevision | Immutable source revision | Full Git SHA; never identify a run by branch head alone |
| ChangeSet | Diff and contextualized change facts | Derived from base and target revisions; not the full test target |
| Feature | Functional capability or increment | Stable identity; may link to multiple Commits |
| FeatureCommitLink | Relates a Feature to one or more Commits | Relationship has provenance and role (implements, modifies, fixes, refactors, etc.) |
| AcceptanceCriterion | Observable condition for Feature acceptance | Has source, authority, version, mandatory flag and review state |
| TestScenario | Reusable or run-scoped verification path | Has purpose, preconditions, steps, expected outcomes and data policy |
| TestPlan | Selected set of System checks and/or Acceptance scenarios | Frozen against a target revision and policy snapshot |

A Commit may touch multiple Features. A Feature may be associated with a commit series. A commit can be classified as incomplete, preparatory, refactoring or shared infrastructure and need not be accepted as a standalone Feature.

### 3.2 Execution and evidence entities

| Entity | Responsibility |
|---|---|
| VerificationCampaign | Coordinates a commit-bound quality evaluation containing one or more plans |
| TestTask | Schedulable unit of work with exact target SHA, scope, idempotency and lifecycle |
| TestAttempt | One concrete attempt to execute a task |
| TestExecution | Executor-level execution record and process/runtime identity |
| ScenarioExecution | Execution of one TestScenario for a purpose |
| StepResult | Structured outcome of a scenario step |
| Observation | Deterministic runtime observation (HTTP, log, trace, DB, message, metric, process, etc.) |
| EvidenceArtifact | Immutable artifact metadata, hash, provenance and external storage key |
| SystemFinding | Evidence-backed technical problem or suspected issue |
| DiagnosticHypothesis | Candidate explanation linked to evidence and confidence; not a confirmed fact |
| AcceptanceEvaluation | Evaluation of criteria against scenario evidence |
| HumanDecision | Append-only human review, UAT or acceptance decision |

A single ScenarioExecution can be referenced by both System Testing and Acceptance Testing only when its actual scope supports both. Each domain stores its own evaluation and rationale; shared evidence does not imply shared verdict.

### 3.3 Two testing domains

**System Testing domain**
- SystemTestPlan / SystemTestProfile
- SystemCheck / TestScenario
- SystemTestExecution / StepResult
- SystemFinding / DiagnosticHypothesis
- SystemQualityReport

It evaluates technical behavior and quality attributes. It may include functional, integration/SIT, regression, resilience, performance, security, compatibility and operational-readiness checks.

**Acceptance Testing domain**
- Feature / FeatureCommitLink
- AcceptanceCriterion
- AcceptanceScenario (a TestScenario with acceptance purpose and criterion links)
- AcceptanceEvaluation
- HumanAcceptanceDecision / UATRecord
- FeatureAcceptanceReport

It evaluates whether all mandatory acceptance criteria are sufficiently supported by evidence and whether a human/business decision is required.

Avoid duplicating the underlying generic TestScenario execution engine. Domain-specific aggregates own their purpose, criteria, policies and result semantics.

## 4. Logical architecture

The logical components below are boundaries, not mandatory deployable services.

```mermaid
flowchart TB
  User[Developer / QA / Business Owner]
  UI[Web Console / API / CLI / CI Adapter]
  Change[Change Intelligence]
  System[System Testing]
  Accept[Acceptance Testing]
  Orchestrator[Campaign and Workflow Orchestrator]
  Scheduler[Task Scheduler]
  Evidence[Evidence and Observation Service]
  Evaluator[Deterministic Result Evaluator]
  AI[Bounded AI Analysis and Planning]
  Worker[Worker / Execution Node]
  Runtime[Runtime Providers]
  Sandbox[Persistent Project Sandbox]
  Runner[Temporary Test Runner]
  Storage[(Relational Metadata + Artifact Storage)]

  User --> UI
  UI --> Change
  Change --> System
  Change --> Accept
  System --> Orchestrator
  Accept --> Orchestrator
  Orchestrator --> Scheduler
  Scheduler --> Worker
  Worker --> Runtime
  Runtime --> Sandbox
  Runtime --> Runner
  Worker --> Evidence
  Sandbox --> Evidence
  Runner --> Evidence
  Evidence --> Evaluator
  Evaluator --> System
  Evaluator --> Accept
  Evidence --> Storage
  Evaluator --> Storage
  AI <--> Change
  AI <--> System
  AI <--> Accept
  AI --> Evidence
```

### 4.1 Application and interaction layer

Responsibilities:
- project/revision registration and target-SHA selection;
- change overview and Feature mapping;
- System Testing and Acceptance Testing workspaces;
- execution progress, findings, evidence and reports;
- human review/UAT decisions;
- CI/CLI integration.

The UI must present System Test outcomes separately from Feature acceptance outcomes. A combined commit overview can aggregate them without hiding scope or uncertainty.

### 4.2 Change Intelligence

Responsibilities:
- validate repository and exact target SHA;
- compare target revision with a selected base revision;
- summarize changed files/symbols and related project context;
- propose affected components and candidate Features;
- link changes to requirements/issues when authoritative references exist;
- produce risk signals and candidate verification scope.

Change Intelligence does not declare a Feature complete solely from a diff. It must distinguish direct change facts from inferred Feature relationships.

### 4.3 System Testing

Responsibilities:
- choose checks based on change impact, risk, project capabilities and policy;
- verify environment readiness and dependencies;
- run deterministic tests and integration profiles;
- capture system observations and structured results;
- create evidence-backed System Findings;
- support targeted diagnosis and regression after fixes.

System Testing is not synonymous with API Testing. HTTP execution is one possible step adapter. The same domain may orchestrate unit/integration commands, database assertions, queue checks, health checks, load tests or security tools.

### 4.4 Acceptance Testing

Responsibilities:
- identify Features in the target acceptance scope;
- collect authoritative requirements and acceptance criteria;
- ask AI to propose criteria when requirements are incomplete, marking inferred criteria explicitly;
- design business-flow scenarios and map them to criteria;
- execute scenarios and evaluate business outcomes/invariants;
- record UAT and human decisions separately from automated results.

The Acceptance domain must handle asynchronous flows explicitly: a step may publish a message and wait for a correlated state transition, callback or event under a bounded timeout. A successful HTTP response alone is not proof that the business process completed.

### 4.5 Orchestration and scheduling

Responsibilities:
- create a VerificationCampaign for a project and exact target SHA;
- create System Testing and Acceptance Testing plans/tasks;
- model dependencies, concurrency, cancellation and retry policy;
- serialize all checkout/restart/test operations for the same repository sandbox;
- allow independent repositories to execute concurrently subject to worker capacity;
- preserve task and attempt history.

A campaign may contain parallel independent system checks and sequential business scenarios. Dependencies and failure policies must be explicit. Retries require idempotency: read-only checks may be retried more freely than operations that mutate business data.

## 5. Execution plane and runtime architecture

QEP separates the **control plane** from the **execution plane**.

### 5.1 Control plane

The QEP control plane owns:
- project, revision, Feature, criteria and test-plan metadata;
- quality policy and task orchestration;
- worker/resource registration and scheduling;
- execution requests and state reconciliation;
- result validation, evidence indexing, reports and human decisions.

The control plane must not assume that test code or Docker Engine runs on the same machine.

### 5.2 Execution plane

A Worker owns its execution node's:
- repository source workspace managed through qe-monitor or an explicitly authorized Worker implementation;
- Runtime Provider connections;
- sandbox lifecycle operations within approved policy;
- temporary runner lifecycle;
- local process/container observations and artifact upload.

The Worker does not accept arbitrary shell commands or arbitrary Docker instructions from a task payload. It executes validated operation types and versioned configuration contracts.

### 5.3 Worker connectivity modes

The architecture may support both:
- **SSH-managed worker (agentless):** control plane connects to an authorized host using restricted credentials and an allowlisted remote helper.
- **Agent-connected worker:** Worker Agent establishes an outbound connection, registers capabilities, heartbeats, receives task notifications and reports results.

Both modes implement the same logical Worker contract. WebSocket or another push channel may accelerate task delivery; durable task state and polling/reconciliation remain authoritative. Heartbeats indicate liveness, not task success.

### 5.4 Runtime Provider abstraction

Docker is the first Runtime Provider, not a permanent dependency of the core domain. A provider contract should expose constrained operations such as:
- validate runtime capability and health;
- prepare/reuse a project sandbox;
- start/restart an approved workload;
- wait for readiness and report diagnostics;
- create and run a temporary Test Runner;
- collect logs, exit metadata and resource observations;
- stop and clean up only resources explicitly classified as temporary.

Potential future providers include Kubernetes Jobs/Pods or other execution backends. Do not implement Kubernetes support until a real use case justifies it.

### 5.5 Two distinct runtime lifecycles

| Resource | Purpose | Lifecycle |
|---|---|---|
| Persistent Project Sandbox | Long-lived target application and dependencies for one repository | One sandbox per repository; reused; no automatic destruction of containers, volumes or source directory |
| Temporary Test Runner | Executes a single test task/attempt | Created per attempt and automatically cleaned up under its ownership policy |

These lifecycles must not be conflated. The existing P5 DockerExecutor temporary-run cleanup behavior must remain intact. It must never be repurposed to delete persistent Project Sandbox resources.

## 6. qe-monitor and source ownership boundary

Under the adopted environment design:
- qe-monitor is the sole automation identity responsible for Git clone/fetch/checkout and approved repository sandbox preparation.
- Persistent repository source directories live under `/var/lib/qe-monitor/repos/<repository-key>/`.
- One Git repository maps to one persistent source directory and sandbox resource identity.
- Same-repository checkout, restart and test operations are serialized.
- Tasks identify the exact full SHA; the checked-out HEAD is verified before execution.
- QEP reads repository metadata and consumes Worker-reported source/sandbox identity; it does not independently clone or checkout source.
- Containers and volumes for persistent sandboxes are not automatically destroyed. Manual WSL administrator action is required for destruction.
- qe-monitor must not receive unrestricted Docker-group or host-root authority. Use a narrowly scoped, root-owned helper or equivalent privilege boundary with allowlisted operations, repository-key/path validation and audit.

The current implementation does not yet satisfy every target boundary. In particular, existing QEP project registration performs Git operations, and the current qe-monitor task workspace behavior differs from the persistent per-repository sandbox design. Treat migration as a dedicated, reviewed change—not an assumed capability.

## 7. Evidence architecture

### 7.1 Evidence categories

- Source evidence: Commit SHA, diff, file/symbol references, optional scanner output.
- Execution evidence: command, executor, runtime identity, start/end time, exit metadata.
- Protocol evidence: HTTP method/path/status/headers/body subset after redaction.
- Application evidence: structured logs, error events and correlation IDs.
- Distributed trace evidence: trace/span IDs, service boundaries and timing.
- Data evidence: authorized database state snapshots or query assertions.
- Messaging evidence: message metadata, delivery/consumption observations and correlation.
- Quality evidence: parsed test results, assertions, metrics and policy evaluation.
- Human evidence: review comments, UAT outcome and explicit acceptance decision.

### 7.2 Fact and inference separation

Every record should carry:
- project and repository identity;
- full target Commit SHA and, where applicable, base SHA;
- campaign/task/attempt/scenario identity;
- source and collector/provider identity;
- observed timestamp and ingestion timestamp;
- schema/version and content hash where applicable;
- redaction and sensitivity classification;
- whether it is a raw observation, deterministic derived fact, AI inference or human decision.

Raw evidence is immutable or append-only after ingestion. Derived summaries may be regenerated with model/prompt version metadata. AI-generated claims must link to supporting evidence or be marked unsupported.

### 7.3 Runtime API observations

Runtime API collection is scoped to executed scenarios, not exhaustive API discovery:
1. A scenario invokes an HTTP client or produces an instrumented request.
2. A deterministic collector records the interaction and correlation metadata.
3. Secrets and sensitive fields are redacted before persistence or AI processing.
4. Dynamic path templates and operation summaries are derived without replacing raw evidence.
5. AI may explain the interaction's likely role in the business flow.
6. The evaluator checks only the scenario-required interaction and its expected technical/business semantics.

No observation does not imply an endpoint is absent. No endpoint coverage target is imposed across the entire repository.

### 7.4 Evidence integrity and storage

- Relational storage owns identities, lifecycle, references, ordering, policy versions and queryable state.
- Large logs, traces, JUnit files, screenshots and payload artifacts live in controlled file/object storage.
- Persist hashes, sizes, media types, storage keys and retention metadata.
- Keep secrets out of ordinary records and reports.
- Enforce project/repository scope on every query and artifact download.
- Use explicit retention and redaction policies; do not indiscriminately retain full production-like payloads.

## 8. Result and state semantics

Keep these dimensions separate:

| Dimension | Example states |
|---|---|
| Task lifecycle | queued, claimed, running, completed, failed, blocked, cancelled |
| Individual check/scenario result | passed, failed, error, skipped, not_run, unknown |
| System quality conclusion | acceptable, issues_found, blocked, incomplete, review_required |
| Feature acceptance | PASS, FAIL, BLOCKED, UNVERIFIED, REVIEW_REQUIRED |
| Human UAT decision | pending, accepted, rejected, accepted_with_follow_up |

A task can complete successfully while its test result is failed. A task can fail because infrastructure is unavailable without proving a product defect. An AI agent's verdict is not a platform execution result. A human UAT acceptance does not rewrite raw test evidence.

Quality gates evaluate validated persisted evidence under a versioned policy. They do not deploy software. Promotion of stable QEP remains a separate manual operation by the project owner.

## 9. Security and safety boundaries

1. No arbitrary shell, Docker, Compose or script execution from untrusted task input.
2. Use allowlisted operation types and versioned execution profiles.
3. Validate repository key, canonical path, remote identity and exact SHA before source operations.
4. Isolate project sandboxes by container names, networks, ports, volumes, databases, secrets and logs.
5. Do not share mutable state between stable QEP and a test sandbox.
6. Do not grant qe-monitor unrestricted sudo or Docker-group access.
7. Enforce worker authentication, authorization, capability registration, task signing/validation and audit.
8. Apply CPU, memory, PID, disk, timeout and concurrency limits to temporary runners.
9. Redact credentials and sensitive data at collection boundaries.
10. Require explicit approval for destructive actions, persistent sandbox changes, policy changes and human acceptance.
11. Treat test data and target application side effects as potentially persistent; define per-scenario data isolation and cleanup policy.
12. Never automatically destroy persistent sandbox resources or promote a revision to stable QEP.

## 10. Target modular-monolith boundaries

The current backend package is `backend/quality-engine/src/api_discovery/`. The following is a target logical organization, not a one-shot directory migration:

```text
backend/quality-engine/
  apps/
    api/                 # Web/API entry point
    scheduler/           # scheduling process entry point (may be in-process initially)
    worker/              # worker process entry point (may be in-process initially)
  modules/
    project/             # project and repository identity
    change_intelligence/ # Commit, ChangeSet, impact and Feature mapping
    system_testing/      # system plans, checks, findings and diagnostics
    acceptance_testing/  # Feature, criteria, acceptance scenarios and UAT
    test_management/     # reusable scenarios, steps, assertions and test data
    workflow/            # campaign and dependency graph
    task/                # task/attempt lifecycle, cancellation and retry
    execution/           # execution contracts and dispatch
    runtime/             # worker, resource pool, runtime provider and sandbox identity
    evidence/            # observations, artifacts, provenance and redaction
    reporting/           # system and acceptance reports
    governance/          # quality policies, gates, human decisions and audit
    knowledge/           # validated reusable quality experience (later)
    intelligence/        # strategy evaluation/optimization (later)
  shared/
    contracts/
    persistence/
    security/
    observability/
workers/
  adapters/
    python/
    java/
    scanner/
contracts/
  task/
  worker/
  runtime/
  evidence/
infrastructure/
  docker/
  kubernetes/            # future provider; not an immediate requirement
  deployment/
docs/
```

Rules:
- `api` means the platform's application interface, not API testing.
- Keep domain logic independent from Web handlers and provider SDKs.
- System Testing and Acceptance Testing own their policies and result semantics.
- Workflow coordinates; Task owns task state; Execution dispatches; Runtime owns worker/resource abstraction.
- Worker is an execution role/process, not a duplicate copy of all domain logic.
- Keep current scanner code as an adapter until its consumers and migration path are known.
- Do not create empty packages or move all code simply to match this diagram.

## 11. Current implementation mapping

| Existing capability | Target responsibility / treatment |
|---|---|
| projects | Project identity and repository metadata; Git source operations migrate to qe-monitor boundary |
| adapters/java, discovery, models | Optional source-context and technical evidence adapters |
| versioning, diff | CommitRevision, ChangeSet and change evidence |
| ai_analysis | Bounded Change Intelligence / planning collaborator; proposals remain reviewable |
| test_assets | Shared TestScenario/TestCase building blocks; add purpose and domain links |
| execution | Execution contracts and temporary runner provider; preserve current resource cleanup |
| verification/execution_tasks | Task lifecycle and campaign orchestration foundations |
| verification/service and result parsing | Evidence ingestion and deterministic result evaluation |
| quality_gate, findings, repair | Governance, System Findings and quality feedback; clarify system vs acceptance ownership |
| qe-monitor integration | Worker-side source and persistent sandbox management; current contract needs migration |
| current HTML/JavaScript Web app | Incrementally expose separate System Testing and Acceptance Testing journeys |

The existing API/DTO scanner is implemented and must not be deleted as part of this architecture-document change. First inventory its consumers, persisted data and Web routes. Reclassify it as optional source context unless a future product decision restores it as a primary workflow.

## 12. Deployment evolution

### Phase A: reliable single-node modular monolith
- API, scheduler and worker may run in one deployment/process while respecting logical contracts.
- Docker is the first Runtime Provider.
- qe-monitor owns repository checkout and persistent sandbox operations.
- One stable QEP deployment and isolated persistent test sandbox per repository.
- Full SHA, task idempotency, same-repository serialization and durable evidence.

### Phase B: separated local processes
- Separate API, Scheduler and Worker process entry points.
- Durable task queue/state and worker heartbeat/capability records.
- Recovery/reconciliation for task attempts and external runtime resources.
- No microservice requirement; local IPC or database-backed coordination may suffice.

### Phase C: multiple execution nodes
- Worker registration, labels/capabilities, resource capacity and health.
- SSH-managed and Agent-connected worker modes behind one Worker contract.
- Scheduler chooses a suitable worker based on required capabilities and available resources.
- Push notification plus polling/reconciliation; persisted task state remains authoritative.

### Phase D: additional runtime providers
- Add Kubernetes or another provider only when demanded by real deployments.
- Preserve the same task, scenario, evidence and result contracts.
- Keep provider-specific resource identities behind adapters.

### Phase E: governed knowledge and strategy improvement
- Promote validated System Testing and Acceptance Testing experience into scoped Quality Knowledge.
- Evaluate planning, test selection, diagnosis and strategy versions independently.
- Run controlled experiments with measurable outcomes and rollback.
- Learning never changes deterministic test results or human acceptance decisions.

## 13. Migration and implementation sequence

1. **Documentation and domain calibration** — adopt this product definition and architecture; identify contradictions in older API-discovery-first docs.
2. **Current-state dependency audit** — map scanner/API asset consumers, test assets, execution, verification and UI; do not delete code.
3. **Domain contract design** — define CommitRevision, Feature, AcceptanceCriterion, TestScenario purpose, SystemFinding, AcceptanceEvaluation, evidence provenance and state semantics.
4. **Evidence foundation** — standardize observation/artifact contracts, redaction and immutable provenance; retain existing parsers and artifact storage where suitable.
5. **System Testing vertical slice** — deliver one useful commit-bound system check through planning, execution, evidence, finding and report.
6. **Acceptance Testing vertical slice** — deliver one Feature with explicit criteria and a multi-step business scenario, with deterministic assertions and an acceptance report.
7. **Runtime observation slice** — capture HTTP interactions for the selected scenario; only then add broader OTel/log/database/message adapters as justified.
8. **qe-monitor sandbox boundary migration** — remove QEP-owned Git checkout from the registration/execution path and implement persistent per-repository sandbox operations through the constrained Worker boundary.
9. **Worker and distributed execution evolution** — separate process roles, then add multiple nodes only when single-node capacity or network topology requires it.
10. **Knowledge and strategy evaluation** — only after evidence quality and repeated workflows are reliable.

Do not couple steps 5–7 to a full distributed-worker rewrite. A reliable single-node execution path should validate the domain contracts first.

## 14. Architecture decisions to defer

- Exact event-bus product and transport protocol.
- Mandatory Agent deployment versus SSH-managed workers.
- Kubernetes provider implementation.
- Global API catalogue or endpoint coverage model.
- Universal workflow designer before the first vertical slices prove required constructs.
- Full multi-tenant SaaS, billing and enterprise RBAC.
- Automatic feature-to-commit inference without human review.
- Automatic stable deployment or promotion.

## 15. Acceptance criteria for this architecture

The architecture is considered implemented only when the relevant code and tests demonstrate:
- System Testing and Acceptance Testing are separately identifiable in plans, results and reports.
- Commit tasks bind to a full immutable SHA and execute against that exact sandbox revision.
- Features can relate to multiple Commits and Commits can relate to multiple Features.
- Acceptance criteria preserve source, authority, version and review state.
- System Findings and acceptance evaluations have distinct result semantics.
- Raw observations, deterministic facts, AI hypotheses and human decisions remain distinguishable.
- Runtime observations are scenario-scoped and do not create exhaustive API coverage obligations.
- Same-repository sandbox operations are serialized and isolated from stable QEP.
- Persistent Project Sandbox lifecycle is distinct from temporary Test Runner cleanup.
- Worker/runtime operations are constrained, auditable and resource-limited.
- Automated quality outcomes never trigger stable QEP promotion.

These criteria are target acceptance conditions, not a statement that the current code already passes them.

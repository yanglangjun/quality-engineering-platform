# Product Direction: Commit-Driven Quality Engineering

- Status: Adopted product direction; implementation is incremental
- Date: 2026-12-31
- Scope: Product definition and user-facing quality workflows
- Related architecture: [Commit-Driven Quality Engineering Architecture](../architecture/COMMIT_DRIVEN_QUALITY_ARCHITECTURE.md)
- Governance: [ADR-002 Stable QEP and Persistent Per-Repository Test Sandboxes](../decisions/ADR-002-stable-and-sandbox-environments.md)

## 1. Product definition

QEP is an AI-assisted quality engineering platform that takes a code change as the entry point and provides two complementary quality capabilities:

1. **System Testing** discovers technical problems in and around the changed system, establishes their scope, and gathers traceable evidence that helps engineers understand and locate them.
2. **Acceptance Testing** determines whether the changed or completed feature satisfies explicit business and product acceptance criteria.

The product is **commit-driven, feature-oriented, evidence-based**:

- A **Commit** is the immutable change trigger and traceability unit.
- A **Feature** is the functional increment whose completeness is evaluated.
- An **Acceptance Criterion** states an observable condition that must hold.
- A **Test Scenario** describes an executable verification path.
- **Evidence** supports findings and conclusions.

QEP is not positioned as a traditional API test-case management platform, a source-code scanner, or a generic CI runner. HTTP requests, source analysis, database queries, message inspection, logs, traces, unit-test commands and other tools are means of verification—not the product's primary organizing concepts.

## 2. Product problem and value

A code change can compile and pass unit tests while still containing integration defects, broken system behavior, incomplete business functionality, or failures that are difficult to diagnose. Teams also tend to under-test cross-service and asynchronous business flows because they are more expensive to design and maintain than isolated endpoint checks.

QEP addresses two different questions:

- **What is technically wrong, where is the evidence, and what should be investigated?**
- **Does the intended feature work completely enough to be accepted?**

The platform should reduce the effort required to discover, explain, verify and accept changes. It must not create false confidence by treating an HTTP 200 response, a green process exit code, an AI-generated statement, or incomplete evidence as proof of correctness.

## 3. Product users and outcomes

| User | Primary need | QEP outcome |
|---|---|---|
| Backend / full-stack developer | Understand regressions and technical failures introduced by a change | Evidence-backed system findings and diagnostic direction |
| Test developer / quality engineer | Design and execute meaningful verification beyond isolated endpoints | Reusable system checks and business acceptance scenarios |
| Engineering lead | Understand change risk and whether a feature is ready | Commit-level quality view, feature acceptance status and traceability |
| Product / business owner | Confirm the delivered behavior meets agreed expectations | Reviewable acceptance criteria, scenario outcomes and unresolved gaps |

The initial implementation remains backend-focused. Browser interaction, visual behavior and frontend usability are manually checked by the project owner unless a separate scope decision adds automated browser testing.

## 4. Two core testing domains

### 4.1 System Testing

**Purpose:** Find technical quality problems, characterize their impact, and establish evidence that points toward the affected component, dependency, data, execution stage or failure mechanism.

System Testing is broader than System Integration Testing (SIT). SIT is one important activity within system-level verification; it is not a synonym for the entire System Testing domain.

The platform may support the following testing concerns according to project risk and available environments:

| Concern | Example questions |
|---|---|
| Functional/system behavior | Does the system behave correctly for relevant inputs and states? |
| Integration (including SIT) | Do modules, services, databases, queues and external dependencies collaborate correctly? |
| API/protocol interaction | Does a required interaction occur and produce the expected contract and semantics? |
| Regression | Did the target revision break previously verified behavior? |
| Error handling and resilience | Are timeout, retry, partial failure, duplicate delivery and recovery handled safely? |
| Data consistency | Do persisted state, events and derived state remain consistent? |
| Performance and capacity | Are latency, throughput and resource use within agreed limits? |
| Security and authorization | Are authentication, authorization, input handling and data boundaries enforced? |
| Compatibility and configuration | Does the system behave correctly under supported versions and configurations? |
| Operational readiness | Are health checks, startup, shutdown and dependency readiness reliable? |

Not every project or commit needs every test type. QEP should select tests based on change impact, risk, project policy, environment capability and available evidence.

A System Finding should, where possible, contain:
- the observed symptom and affected system/component;
- the exact project revision and execution context;
- reproducible steps or a traceable scenario;
- raw evidence references (request/response, logs, trace spans, database observations, test output, metrics, etc.);
- confirmed facts separated from AI hypotheses;
- suspected cause, confidence and alternative explanations;
- impact/risk assessment and recommended investigation direction.

A diagnostic hypothesis is not a confirmed root cause. QEP must preserve that distinction.

### 4.2 Acceptance Testing

**Purpose:** Determine whether a Feature satisfies its agreed acceptance criteria and is ready for the relevant human or delivery decision.

Acceptance Testing is outcome-oriented. It may include automated acceptance checks and human UAT. These terms must not be conflated:

- **Acceptance Testing** is QEP's broader product domain for verifying feature acceptance criteria.
- **UAT (User Acceptance Testing)** is the business/user-led activity that confirms the solution is fit for intended use and supports a human acceptance decision.
- Automated business-flow tests can provide evidence for acceptance, but they do not automatically replace business-owner UAT or authorize release.

Acceptance criteria should be observable and testable. Examples:
- A user can submit an order and receives a valid order identity.
- Inventory is reserved or decremented according to the agreed rule.
- A successful payment moves the order to the expected state.
- A payment callback is idempotent and does not create duplicate fulfillment.
- A refund restores the expected financial and order state.

A complete business scenario may cross multiple APIs, services, databases, messages, callbacks and asynchronous jobs. QEP should validate the business outcome and important invariants, not merely the status code of each HTTP request.

Acceptance result states:
- **PASS** — all required criteria in scope have sufficient passing evidence.
- **FAIL** — at least one required criterion has clear, reproducible failing evidence.
- **BLOCKED** — execution could not proceed because an environment, dependency, permission or external prerequisite was unavailable.
- **UNVERIFIED** — one or more required criteria lack sufficient evidence or were not executed.
- **REVIEW_REQUIRED** — the criterion or expected business rule is ambiguous and requires an authorized human decision.

A Feature must not be marked PASS if any mandatory criterion remains blocked, unverified or unresolved.

## 5. Relationship between System Testing, SIT and UAT

The two QEP domains are organized by **testing purpose**, not by a rigid execution sequence.

| Term | Meaning in QEP |
|---|---|
| System Testing | Broad technical verification of the system and its relevant quality attributes |
| SIT | Integration-focused subset of System Testing |
| Acceptance Testing | Verification against feature/product/business acceptance criteria |
| UAT | User/business-led acceptance activity and decision |

System Testing may run before, during or after an acceptance scenario:
1. Before acceptance: verify environment readiness, dependencies, migrations, health and baseline quality.
2. During acceptance: observe technical interactions and collect diagnostic evidence while business scenarios execute.
3. After acceptance failure: perform targeted diagnostics, regression checks or deeper system investigation.
4. After a fix: rerun the relevant system checks and acceptance scenarios.

A single execution can support both domains, but it must retain separate purposes and conclusions. For example, an order-placement scenario may fail acceptance because the order remains pending; System Testing may use its HTTP, trace, database and queue evidence to identify a callback-consumer error.

## 6. Commit, Feature and acceptance model

Commit and Feature are not one-to-one:
- One Commit may affect multiple Features or shared infrastructure.
- One Feature may be completed across a series of Commits.
- A Commit may be work-in-progress and not independently deliver a complete Feature.
- A Feature can be re-evaluated against a later target revision without rewriting earlier historical results.

QEP uses the following relationship:

`Commit(s) → Change Analysis → Feature(s) → Acceptance Criteria → Test Scenario(s) → Evidence → Decision`

The exact target is always a full immutable Git Commit SHA. Execution uses the complete repository state at that SHA in its isolated test sandbox. Diff analysis helps explain the change and select relevant checks; it is not a substitute for testing the complete target state.

Acceptance criteria must record their origin:
- user story, issue, requirement or product specification;
- project-specific rule or contract;
- explicit human-provided instruction;
- AI inference from code, tests or surrounding context.

AI-inferred criteria must be labelled as inferred, include rationale and confidence, and must not be silently promoted to authoritative business rules. Material ambiguity leads to REVIEW_REQUIRED.

Feature lifecycle should support at least: proposed, in progress, ready for verification, accepted, rejected/needs changes, and superseded. The exact lifecycle may be refined during implementation. A sequence of commits can remain linked to one Feature until the feature owner declares its acceptance scope complete.

## 7. Runtime observation and API handling

QEP does not require a complete manually maintained API catalogue or a source scanner to discover every endpoint before testing.

During a relevant test scenario, QEP may collect runtime observations through supported mechanisms such as:
- the test executor's HTTP client or controlled proxy;
- application instrumentation / OpenTelemetry;
- application and gateway logs;
- database and message-system observations where authorized.

The initial practical scope should be narrow: capture HTTP interactions and execution evidence during selected scenarios, then use AI to summarize observed endpoint templates and their role in the current business flow.

Rules:
1. Deterministic collectors establish raw observations; AI interprets them.
2. Preserve raw evidence and separate it from AI-generated summaries and hypotheses.
3. An endpoint not observed during a scenario is not proof that it does not exist.
4. An endpoint not needed by the selected business flow is not a defect merely because it was not exercised.
5. Only judge the interfaces and system interactions required by the current scenario against their expected behavior.
6. HTTP 2xx is not sufficient proof of business success.
7. Normalize dynamic path values only as a derived view; retain the original observation securely.
8. Redact credentials, tokens, personal data and other sensitive payloads before persistence or AI processing. Apply project policy and data-retention controls.
9. Do not introduce HTTPS interception or invasive instrumentation without explicit environment trust, certificate and security design.

Source scanners and OpenAPI import may remain optional supporting tools for code context or test setup, but they are not prerequisites for a project or a business acceptance scenario.

## 8. AI responsibilities and boundaries

AI is used to accelerate analysis and planning, not to manufacture facts.

Appropriate uses:
- summarize Commit changes and affected components;
- identify candidate Features and related context;
- propose risk areas and System Testing strategies;
- draft acceptance criteria and business scenarios;
- interpret observed interactions and correlate evidence;
- suggest likely failure locations and alternative hypotheses;
- summarize evidence and explain confidence/limitations.

Required controls:
- distinguish observed facts, deterministic conclusions, AI inferences and human decisions;
- attach evidence references and provenance to claims;
- validate structured AI outputs against versioned schemas;
- require human review for ambiguous business rules, material risk decisions and policy changes;
- never let an AI response directly set a deterministic test result or human acceptance decision.

## 9. Product workflow

1. **Register project and target revision** — select repository and full Commit SHA; qe-monitor prepares or reuses the isolated per-repository sandbox.
2. **Understand the change** — analyze the diff and relevant repository context; identify affected components and candidate Features.
3. **Plan System Testing** — select relevant deterministic checks, integration tests, regression checks and quality attributes according to risk and capability.
4. **Plan Acceptance Testing** — identify Features, obtain or propose acceptance criteria, and design business scenarios.
5. **Prepare and execute** — verify environment readiness; execute approved checks and scenarios in the sandbox.
6. **Observe and collect evidence** — capture structured outcomes, HTTP interactions, logs, traces, data observations and artifacts as authorized.
7. **Analyze** — produce System Findings and diagnostic hypotheses separately from Feature acceptance results.
8. **Evaluate** — calculate System Test outcomes and Feature acceptance states from validated evidence.
9. **Review** — engineers investigate findings; product/business owners review acceptance and perform UAT where required.
10. **Record decision** — preserve the exact SHA, test scope, policy/criteria versions, evidence and human decisions. A passing result never automatically deploys or promotes a revision.

## 10. Reports and quality decisions

QEP should provide two complementary report views linked to the same project, target SHA and execution evidence:

### System Quality Report
- selected system checks and coverage scope;
- pass/fail/error/blocked/not-run outcomes;
- System Findings with severity, affected component and evidence;
- diagnostics, confirmed facts and hypotheses;
- environment, dependency, performance and security observations;
- limitations and unverified areas.

### Feature Acceptance Report
- Commit(s) and target SHA;
- Features in scope and their lifecycle;
- acceptance criteria with source and authority;
- scenario execution and evidence per criterion;
- PASS/FAIL/BLOCKED/UNVERIFIED/REVIEW_REQUIRED result;
- unresolved questions and human UAT/acceptance decisions.

A combined revision overview may summarize both reports, but must not collapse their meanings into a single unexplained green/red status.

## 11. Scope and non-goals

### Initial product scope
- Commit-bound backend verification against an isolated sandbox.
- System Testing foundations: environment/readiness checks, deterministic backend checks, selected integration/API execution, regression checks, structured logs and artifacts.
- Feature-based Acceptance Testing with explicit criteria and business-flow scenarios.
- Runtime capture of interactions produced by selected scenarios, initially focusing on HTTP observations.
- Evidence-backed findings, separate acceptance decisions and human review.
- Manual frontend/browser acceptance by the project owner.

### Not required for the initial scope
- Exhaustive discovery or coverage of every API in a repository.
- Mandatory source scanning or mandatory OpenAPI import for every project.
- A generic API catalogue as the primary product object.
- Full browser automation, visual regression or end-user device farms.
- Immediate support for every language, framework, protocol or test type.
- Autonomous production deployment or automatic promotion of QEP's stable version.
- Treating every Commit as a complete, independently acceptable Feature.

## 12. Product success measures

Measure useful outcomes rather than raw endpoint count:
- proportion of in-scope Features with explicit, reviewable acceptance criteria;
- proportion of mandatory criteria supported by sufficient evidence;
- confirmed defects discovered per relevant change/risk area;
- diagnostic usefulness: findings with reproducible evidence and correctly identified affected components;
- false-positive and false-negative rates from reviewed outcomes;
- time from failed scenario to actionable diagnosis;
- regression detection and recurrence rates;
- execution reliability and environment-blocked rate;
- human review effort and acceptance-cycle time.

API count and endpoint coverage may be diagnostic metrics for a specific scenario, but they are not the platform's north-star metrics.

## 13. Relationship to existing QEP capabilities

The new direction changes product priority and domain ownership; it does not require deleting useful implementation prematurely.

| Existing capability | New role |
|---|---|
| Java API / DTO scanner and source evidence | Optional source-context provider for System Testing and AI planning |
| API/schema relationships | Supporting technical dependency/context evidence |
| Revision snapshots and diff | Commit change understanding and impact input |
| AI risk analysis and proposals | Candidate System Testing strategy and Feature/criteria proposals |
| TestScenario / TestCase | Reusable executable checks and scenario building blocks; not the top-level product identity |
| HTTP workload / executor | One execution mechanism among others |
| JUnit parser and result reconciliation | Deterministic result/evidence ingestion |
| Quality gates, Findings and repair traceability | Shared governance and system-quality feedback |
| qe-monitor and repository sandbox | Exact-SHA source and isolated test-environment lifecycle |

Do not remove scanner or API assets until dependencies, migrations and replacement paths have been reviewed. Reclassify and evolve incrementally.

## 14. Release and environment governance

The product direction does not weaken the existing stable/sandbox rules:
- one stable QEP management deployment;
- one persistent sandbox per source repository, isolated from stable QEP and other repositories;
- full SHA required for every test task;
- same-repository source checkout, restart and execution are serialized;
- qe-monitor is the sole automation identity for repository source operations and approved sandbox lifecycle operations;
- persistent sandboxes and their containers/volumes are not automatically destroyed;
- automated test success is evidence, not release authorization;
- only the project owner manually promotes an accepted QEP revision to stable.

See ADR-002 for the binding environment and promotion guardrails.

## 15. Open decisions for later design

These are deliberately not assumed to be implemented by this product document:
- exact Feature identity and linking to GitHub Issues, PRs or product requirements;
- whether Feature acceptance criteria are versioned independently or frozen per acceptance run;
- first supported runtime observation mechanism and payload-redaction policy;
- first System Testing profiles and project capability model;
- whether business scenario authoring is primarily visual, declarative or AI-assisted;
- cross-service trace correlation and asynchronous completion semantics;
- policy for test data creation, cleanup and persistent sandbox state;
- how human UAT records and authorized sign-off are represented.

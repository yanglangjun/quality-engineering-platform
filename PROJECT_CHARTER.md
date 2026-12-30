# Product Charter

## Vision

Build an **Autonomous Quality Engineering System**: a continuously improving software quality engineering system based on a deterministic quality engine, with AI agents as bounded planning and execution collaborators, knowledge accumulation and strategy optimization as its growth mechanism, and humans as the supervision and authorization center.

The long-term direction combines knowledge-driven reuse with evidence-based strategy optimization. A run, log or Agent self-report is experience—not automatically validated knowledge or proof of quality.

## Product positioning

The system maintains a traceable chain from project/revision and source facts through quality assets, change impact, risk analysis, test design, controlled execution, validated evidence, findings, repair work and measurable quality improvement. It is not merely an AI test generator, chat assistant, generic coding agent, source scanner or test runner.

Three core domain systems define the target product:
1. **Quality Engineering System:** performs quality engineering and owns deterministic facts, execution records and quality governance.
2. **Quality Knowledge System:** captures, validates, versions, publishes and monitors reusable engineering knowledge.
3. **Quality Intelligence System:** independently evaluates agents, knowledge and strategies, then supports controlled experiments and optimization.

Quality Experience is the evidence-backed bridge between engineering execution and trusted knowledge.

## Primary users

- Test developers and quality engineers.
- Backend developers.
- Engineering leads responsible for release confidence.
- In later deployment modes, platform operators and enterprise quality administrators.

## Core product responsibilities

1. Discover software quality facts from source and supported project artifacts.
2. Maintain reusable, versioned quality assets and their relationships.
3. Compare revisions and identify affected APIs, schemas and tests.
4. Use bounded AI capabilities to analyze risks, propose test designs and assist diagnosis.
5. Keep generated proposals separate from approved test assets and formal quality facts.
6. Plan, authorize, schedule and execute verification through controlled infrastructure.
7. Parse real results, persist structured outcomes and retain supporting evidence.
8. Convert evidence-backed findings into traceable repair tasks and verify fixes through regression.
9. Accumulate execution experience and promote only validated, scoped knowledge.
10. Independently evaluate agent, tool, knowledge and strategy effectiveness.
11. Improve strategies through controlled experiments, approval, rollout, monitoring and rollback.

## Responsibility and authority boundaries

- **Deterministic quality engine:** owns source-derived facts, revision identity, deterministic diff/impact, execution state, parsed outcomes, evidence integrity and quality-gate decisions. Historical quality facts cannot be rewritten by an Agent.
- **AI agents/providers:** consume authorized context and propose plans, analyses, test designs, diagnoses and actions. They are replaceable, bounded, attributable and auditable; they cannot fabricate evidence, change deterministic outcomes or bypass approvals/gates.
- **Knowledge system:** separates observed experience, candidate knowledge and validated/published knowledge; records provenance, scope, versions, confidence, approval and subsequent effectiveness.
- **Intelligence system:** evaluates outcomes independently of Agent self-report and manages strategy versions/experiments; it does not own test-result truth or gate adjudication.
- **Human:** defines goals and risk policy, resolves ambiguity, grants material permissions, approves promotions where required, and makes release/risk-acceptance decisions.
- **External tools/integrations:** Git providers, CI systems, model providers, Docker and other tools integrate through replaceable adapters; no single vendor is a mandatory core dependency.

## Initial product scope

- Local, single-service modular monolith.
- Java Spring MVC / Spring Boot as the first source/runtime target, with RuoYi SB3 as the initial fixture.
- Source-backed API/DTO/schema discovery, revision-aware snapshots/diffs and impact analysis.
- AI-assisted risk analysis and reviewed test proposals.
- Managed test assets, regression planning, controlled execution and evidence pipeline.
- Quality gates, findings and repair traceability in the backend, with Web workflows completed incrementally.

## Long-term deployment options

Local standalone, CLI, CI integration, independent platform service, hosted SaaS, enterprise private deployment, and hybrid control-plane/customer-runner deployment are target options, not current capabilities or Stage 2 requirements.

## Non-goals and constraints

- No premature microservice decomposition or distributed runner fleet.
- No autonomous self-modification without evidence, policy, authorization, audit and rollback.
- No automatic promotion of raw execution experience into trusted knowledge.
- No cross-tenant or cross-project sharing of private source, business rules, defects or execution records by default.
- No proprietary foundation model requirement or mandatory GitHub/GitLab/cloud-vendor dependency.
- No assumption that AI narratives or imported reports are authoritative execution outcomes.

## Product principles

Facts before inference; every AI judgment links to authorized context and evidence; experience, validated knowledge and executable strategy remain separate; knowledge and strategies are versioned, scoped, measurable and reversible; quality-gate adjudication remains deterministic; autonomous actions are constrained by permission, approval, policy, budget and audit; prefer a modular monolith until operational evidence justifies distribution.

## Success criteria

A user can connect a project, inspect source-backed quality assets and changes, review AI-assisted test proposals, run controlled verification, inspect validated results/evidence, and manage quality findings and repairs. Later, the platform can capture experience, publish verified knowledge, evaluate strategy effectiveness and safely improve quality workflows.

## Change control

Every scope expansion must identify the user problem, required facts/data, implementation cost, dependencies, acceptance evidence, safety/tenant impact and simpler alternatives.

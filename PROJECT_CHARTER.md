# Product Charter

## Vision

Build an AI-driven software quality engineering platform that helps engineering teams understand what their software exposes, how it changes, what may break, what should be tested, and what the real verification results show.

## Product positioning

The platform is built on software quality assets, centered on version change and risk analysis, powered by a replaceable AI quality engineer, and closed by platform-managed verification execution and quality governance.

It is not a chat interface wrapped around a coding agent, a source scanner alone, or a generic test runner. Its differentiated value is the persistent, traceable relationship between software structure, changes, risks, tests, execution evidence, and quality history.

## Primary users

- Test developers and quality engineers.
- Backend developers.
- Engineering leads responsible for release confidence.

## Core product responsibilities

1. Discover software quality facts from source and supported project artifacts.
2. Maintain reusable and versioned quality assets and their relationships.
3. Compare revisions and identify affected APIs, schemas, and tests.
4. Use AI to analyze risks, propose test scenarios, and assist failure diagnosis.
5. Let people review and approve material AI-generated proposals.
6. Create, schedule, and execute verification tasks inside the platform.
7. Parse real results, persist structured outcomes, and retain supporting artifacts.
8. Support quality gates, traceable findings, history, and CI integration.

## Responsibility boundaries

### Platform
Owns project/revision identity, asset records, relationships, execution task lifecycle, executor orchestration, result validation, persistence, reports, evidence, and quality policy enforcement.

### AI quality engineer
Consumes authorized quality context and proposes structured analyses, test designs, and diagnoses. It is replaceable and must not be the authority for whether a test passed.

### Human
Defines intent and quality policy, resolves ambiguity, reviews material proposals, and makes release or risk-acceptance decisions.

### External tools and agents
Claude Code, other agents, CI systems, and model providers may assist or integrate through explicit interfaces. They do not replace the platform's formal execution and record-keeping responsibilities.

## Initial scope

- One project at a time; Java Spring Boot / Spring MVC first.
- API, DTO/schema, validation/serialization metadata, and source evidence.
- Revision-aware asset snapshots and change analysis.
- AI-assisted risk analysis and test design after quality context is reliable.
- Platform-managed API verification execution, structured result ingestion, and evidence persistence.
- A focused CLI/API-first delivery; a complex web UI is not a prerequisite.

## Non-goals for the initial product

- A general-purpose autonomous coding agent or agent orchestration framework.
- Immediate support for every language, framework, protocol, or UI automation technology.
- Distributed execution fleets, complex multi-tenant enterprise administration, billing, or enterprise compliance workflows.
- A proprietary foundation model.
- Treating imported Markdown reports or AI narratives as authoritative test outcomes.

## Product principles

- Facts before inference; unknown values remain unknown.
- Source evidence and revision identity accompany discovered assets.
- AI outputs are structured, validated, attributable, and reviewable.
- Only actual test execution and deterministic result processing establish test outcomes.
- Structured records are authoritative; logs, reports, and attachments are retained as evidence.
- Execution is isolated, bounded, and least-privileged.
- Keep modules understandable and avoid speculative empty abstractions.
- Preserve a working non-AI foundation for discovery, diffing, execution, and result validation.

## Success criteria

A user can connect a supported project, discover and inspect its API/schema quality assets, compare revisions, understand change risk, review AI-assisted test proposals, launch verification within the platform, and inspect persisted results with traceable evidence.

## Change control

Every scope expansion must identify the user problem, required quality facts, implementation cost, dependencies, acceptance evidence, and simpler alternatives. Do not expand into a generic enterprise platform without demonstrated need.

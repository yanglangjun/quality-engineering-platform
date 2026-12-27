# AI-Driven Software Quality Engineering Platform

An open-source, AI-driven software quality engineering platform. It builds a trustworthy, versioned model of software quality assets, uses AI to analyze change risk and design tests, and closes the loop through platform-managed verification execution, structured results, evidence, and quality governance.

> **Product direction:** quality assets are the foundation; change impact and risk are the core; AI is the intelligent engineering assistant; real execution and traceable results close the loop.

## Why this platform

Traditional API test tooling often starts with manually written test cases and an execution runner. This platform starts earlier: it continuously discovers and relates the facts that tests depend on.

The platform is responsible for:
- Discovering and maintaining API, DTO/schema, test, version, and evidence assets.
- Tracking revisions and explaining what changed and what may be affected.
- Creating and scheduling verification runs.
- Executing tests through controlled execution infrastructure.
- Validating, storing, and reporting real execution results and evidence.
- Supporting quality gates, history, and auditability.

AI capabilities are replaceable collaborators. They can analyze quality context, propose risk assessments and test designs, and help diagnose failures. AI-generated conclusions are not execution results: the platform validates structured outputs, and only actual execution plus deterministic result processing can establish test outcomes.

## Product workflow

`Project and revision → quality asset discovery → asset relationships → version diff and impact analysis → AI-assisted risk analysis and test design → test asset review → platform-managed execution → structured results and evidence → quality governance`

## Initial product scope

- Initial system under test: Java Spring Boot projects, validated against the RuoYi Spring Boot 3 fixture.
- Initial quality surface: Spring MVC APIs, DTOs, request/response schemas, validation and serialization rules, and source evidence.
- Initial users: test developers, backend developers, and engineering leads.
- Initial delivery: a focused, explainable single-project workflow. A CLI and machine-readable interfaces may precede a full web UI.

## Architecture principles

1. **Facts before inference.** Preserve source-backed quality assets and evidence; distinguish facts, unknowns, and AI hypotheses.
2. **AI is replaceable.** Do not bind core workflows or data models to one model vendor, coding agent, or prompt format.
3. **The platform owns formal verification.** Platform-managed tasks, execution, result validation, and persistence are the authoritative quality record.
4. **Real results only.** Never mark a test passed because an AI agent says so. Parse actual test results and distinguish assertion failures from infrastructure errors.
5. **Traceability by default.** Relate project revisions, assets, test cases, runs, findings, reports, and artifacts.
6. **Human review at meaningful boundaries.** Require review for ambiguous extraction, material risk decisions, and quality policy changes.
7. **Start narrow.** Implement Java Spring Boot first; expand languages and execution backends only after the core workflow is reliable.

## Current implementation status

Implemented:
- Technology-neutral API discovery core, adapter protocol, registry, dispatcher, and normalization boundary.
- Java Tree-sitter Spring MVC Controller route discovery.
- API lifecycle/deprecation model and initial DTO/schema data models.
- Source evidence model and unit/integration verification against the RuoYi source fixture.

Not yet implemented:
- Java DTO/schema scanner and complete inherited-field/validation/Jackson extraction.
- API-to-request/response-schema relationship discovery.
- Persisted project revisions, asset snapshots, and change-impact analysis.
- AI provider integration and governed AI workflows.
- Test asset management and platform-managed test execution/persistence.
- Quality reports, gates, history, and CI integration as product capabilities.

The current scanner is a foundation, not a completed quality platform. See [Roadmap](docs/ROADMAP.md) and [Platform Architecture](docs/architecture/PLATFORM_ARCHITECTURE.md).

## Development and verification

The repository's `/verify-commit` workflow is an external, read-only developer verification process for this repository. It is not the future product execution engine. The product's internal verification capability will execute tests for connected systems under test and persist structured outcomes and artifacts.

See:
- [Platform architecture](docs/architecture/PLATFORM_ARCHITECTURE.md)
- [Quality execution architecture](docs/architecture/QUALITY_EXECUTION_ARCHITECTURE.md)
- [AI quality engineer design](docs/architecture/AI_QUALITY_ENGINEER.md)
- [API asset specification](docs/architecture/API_ASSET_SPECIFICATION.md)
- [Roadmap](docs/ROADMAP.md)

## Repository principles

- Keep the system under test independent and read-only during discovery.
- Prefer small, verifiable increments over speculative abstractions.
- Keep formal records structured; reports and logs are evidence artifacts, not the sole source of truth.
- Never describe planned functionality as implemented.
- Keep secrets out of source control and execution artifacts.

## License

MIT. See [LICENSE](LICENSE).

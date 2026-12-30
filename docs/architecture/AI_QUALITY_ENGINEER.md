# AI Quality Engineer Architecture

## Role

The AI quality engineer is a replaceable reasoning capability inside the software quality platform. It uses platform-owned quality context to propose risk analysis, test design, and failure diagnosis. It is not the system of record, execution engine, or autonomous authority for quality decisions.

## Supported responsibilities

- Explain changes between project revisions using asset diffs and relationships.
- Prioritize potentially affected APIs, schemas, and test assets.
- Propose risk assessments with explicit rationale and evidence references.
- Design test scenarios and candidate cases from API/schema constraints and known behavior.
- Diagnose failed executions using persisted logs, case results, and source evidence.
- Suggest follow-up verification or quality improvements.

## Provider boundary

Define a provider-neutral interface around the minimum required operations: model/provider identity, structured generation, supported capabilities, and normalized error/usage metadata. Keep provider SDKs and vendor-specific options inside provider adapters.

Do not make core product workflows depend on Claude Code, a particular model API, or a proprietary agent runtime. Provider selection and credentials belong to secure configuration.

## Quality context

Context should be assembled by the platform, not improvised from unrestricted repository access. It may include:
- Project and immutable revision identity.
- Relevant API and schema assets.
- Source Evidence references and bounded excerpts.
- Deterministic asset changes and impact relationships.
- Related test scenarios/cases and historical outcomes.
- Findings and applicable quality policies.

Context must be scoped to the task and carry provenance. Untrusted source text, logs, and external content must be clearly delimited as data, never treated as trusted instructions.

## Structured outputs

AI outputs must use versioned schemas. Examples include RiskAssessment, TestScenarioProposal, TestCaseProposal, and FailureDiagnosis. Validate required fields, referenced asset IDs, enum values, and evidence references before storing or acting on the result.

Invalid or unsupported output is rejected or retained as a failed proposal with diagnostics; it must not silently mutate authoritative assets.

## Human review and lifecycle

Separate generated proposals from approved quality assets. Material changes to test assets, risk acceptance, or quality policy require explicit human review according to policy. Store provider/model identity, context version, schema version, validation status, reviewer, and timestamps.

## Authority limits

- AI may propose a risk level; it cannot change the underlying deterministic change facts.
- AI may generate test code or test cases; execution requires platform policy and authorization.
- AI may diagnose a failure; the actual result remains the parsed execution outcome.
- AI may summarize evidence; it cannot fabricate evidence or mark a run passed.
- AI output never bypasses access control, execution isolation, or quality gates.

## Evaluation

Evaluate AI capabilities against reviewed examples with measurable criteria: factual grounding, asset-reference validity, schema validity, useful test coverage, false-positive/false-negative risk ranking, and diagnosis accuracy. Keep evaluation datasets and expected results separate from production prompts.

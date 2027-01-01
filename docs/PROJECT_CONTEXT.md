# QEP Project Context

## Product identity

QEP is the sole product: a software quality verification platform that links confirmed requirements to exact code changes and produces evidence-backed verification reports.

## Core user interaction

A verification task is created from two business inputs:
- a confirmed requirement version containing acceptance criteria;
- a code change Diff bound to a repository, base Commit SHA, and target Commit SHA.

The platform generates and freezes the task context from the confirmed requirement snapshot and selected code change. The executor derives the verification scope from those inputs.

## Domain entities

Project, Requirement, RequirementVersion, RequirementSnapshot, CodeChange, VerificationTask, VerificationRun, Evidence, VerificationReport, and HumanDecision.

## Component ownership

- QEP defines all business semantics and owns PostgreSQL records.
- qe-monitor is the internal execution engine and follows QEP contracts.
- Claude Code is the external verification executor.
- GitHub Actions runs deterministic checks.
- The user confirms requirements and makes final acceptance decisions.

## Engineering constraints

- Use PostgreSQL for authoritative business data.
- Bind every run and report to immutable requirement and code identities.
- Keep task inputs immutable and events append-only.
- Isolate execution workspaces and credentials.
- Never interpret successful process exit as a passing verification verdict.
- Keep implementation, schemas, tests, deployment, and documentation aligned with the product specification.

See [PRODUCT_SPECIFICATION.md](PRODUCT_SPECIFICATION.md) for the complete normative definition.

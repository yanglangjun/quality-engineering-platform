# Repository Structure

## Purpose

This document distinguishes the **current tracked repository** from the **future target layout**. A target directory is not present merely because it appears in an architecture proposal.

## Current tracked layout (main baseline)

```text
quality-engineering-platform/
├── .claude/                         # Claude rules and local verification skills
├── .github/workflows/               # GitHub Actions CI
├── backend/
│   └── quality-engine/
│       ├── pyproject.toml
│       ├── README.md
│       ├── tests/
│       │   ├── unit/
│       │   └── integration/
│       └── src/
│           └── api_discovery/
│               ├── adapters/         # Java scanners; Python/PHP adapter placeholders
│               ├── ai_analysis/      # AI risk analysis and test proposals
│               ├── cli/              # CI quality-gate status CLI
│               ├── core/             # Adapter protocol, registry, dispatcher
│               ├── diff/             # Deterministic asset diff
│               ├── discovery/        # API/schema relationship discovery
│               ├── execution/        # Local process, Docker executors and resource ownership
│               ├── models/           # Canonical API/schema/evidence/relationship models
│               ├── normalization/    # Canonical asset normalization
│               ├── output/           # Output package; inspect tracked files for active use
│               ├── projects/         # Project registry and Git project operations
│               ├── quality_assets/   # Quality discovery application service
│               ├── test_assets/      # TestScenario/TestCase and regression planning
│               │   ├── regression.py # Regression selection
│               │   └── regression_plans.py # RegressionPlan persistence/service
│               ├── verification/     # Runs, results, gates, findings, repair workflows
│               ├── versioning/       # Revision/snapshot management
│               └── web/              # Python Web server and static HTML/JS
├── docs/
│   ├── architecture/
│   ├── decisions/
│   ├── development/
│   └── product/
├── infrastructure/
│   ├── compose/
│   └── docker/
├── scripts/
│   ├── dev/
│   ├── integrations/ruoyi/
│   └── verification/
├── PROJECT_CHARTER.md
├── PROJECT_CONTEXT.md
├── README.md
└── AGENTS.md / CLAUDE.md
```

The exact file inventory evolves; inspect the Git tree at the target SHA for authoritative path-level detail. The current tree also contains quality_assets/, models/, normalization/ and output/ under api_discovery/; package presence does not imply a separately productized subsystem. The current Web UI is served from the backend package. There is no root-level `frontend/`, no `apps/web/`, and no independent Node/React build or test project.

## Runtime data (not repository source)

The following are runtime/workspace locations and are not expected to be committed:

- `.workspace/platform/projects.sqlite3` — default project registry.
- `.workspace/platform/quality-assets/`
- `.workspace/platform/ai-analyses/`
- `.workspace/platform/test-assets/`
- `.workspace/platform/regression-plans/`
- `.workspace/platform/execution-tasks/`
- `.workspace/platform/verification-records/`
- `.workspace/platform/executor-resources/`
- `.workspace/ruoyi/` — external system-under-test checkout, not platform source.

Runtime roots can be overridden by environment variables and repository-specific settings. This document describes code-defined defaults, not the contents of any developer's local `.workspace`.

## Future target layout

The following is a direction, not the current repository:

```text
quality-engineering-platform/
├── frontend/                         # Stage 4: React + TypeScript + Vite
├── backend/
│   └── quality-engine/               # Python modular monolith
├── packages/                         # Only when contracts/types are truly shared
├── infrastructure/
├── scripts/
├── tests/
└── docs/
```

Do not create empty placeholder directories merely to match this diagram. Stage 3 completes the existing HTML/JavaScript workflows first. Stage 4 introduces `frontend/` only after stage 3 independent acceptance.

## Ownership and boundaries

- `backend/quality-engine/src/api_discovery/`: platform backend source and domain capabilities.
- `backend/quality-engine/src/api_discovery/web/`: current Web server and browser assets.
- `backend/quality-engine/tests/{unit,integration}/`: deterministic backend unit and integration tests.
- `infrastructure/`: platform runtime/verification Docker and Compose definitions.
- `scripts/integrations/ruoyi/`: bootstrap/runtime integration for the external RuoYi fixture.
- `docs/`: architecture, specifications, decisions, product workflow, and verification policy.
- `.workspace/`: local runtime data and external checkouts; never treat it as tracked source or migrate customer source into the platform database.

## Repository strategy

This is a folder-partitioned monorepo. Cross-layer product slices are developed and accepted on `main` against exact commit SHAs. RuoYi remains a separate system under test and must not be mistaken for platform application source.

See [ADR-001: Monorepo Strategy](decisions/ADR-001-monorepo-strategy.md).

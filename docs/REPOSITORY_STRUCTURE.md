# Repository Structure

## Purpose

This repository is the source monorepo for the Quality Engineering Platform. It contains the platform applications, backend services, shared contracts, examples, infrastructure, scripts, tests, and documentation.

It is not a general-purpose workspace for unrelated products.

## Target layout

~~~text
quality-engineering-platform/
├── apps/
│   └── web/                       # The platform's single web application
├── backend/
│   └── quality-engine/            # Python modular-monolith backend
├── packages/
│   ├── api-contracts/             # Cross-application API contracts, when shared
│   └── shared-types/              # Cross-application types, when genuinely shared
├── examples/                      # Small, maintained sample systems under test
├── infrastructure/
│   ├── docker/                    # Dockerfiles and image build definitions
│   ├── compose/                   # Compose application definitions
│   ├── database/
│   └── observability/
├── scripts/
│   ├── dev/                       # Local developer environment entry points
│   ├── build/
│   ├── verification/
│   ├── integrations/
│   │   └── ruoyi/                 # RuoYi bootstrap/runtime/database scripts only
│   └── maintenance/
├── tests/
│   ├── e2e/
│   └── system/
├── docs/
│   ├── product/
│   ├── architecture/
│   ├── development/
│   ├── api/
│   ├── testing/
│   ├── operations/
│   └── decisions/
├── .claude/
├── .github/
└── repository-level configuration files
~~~

This is the target organization, not a requirement to create empty directories in advance. Create directories when they contain maintained assets.

## Directory ownership and boundaries

- apps/: runnable user-facing applications. The initial product has one web application; business capabilities are modules inside it, not separate deployable apps by default.
- backend/: platform backend services. Keep the current Python distribution/import package name api_discovery during the directory migration; package renaming is a separate change.
- packages/: code or machine-readable contracts genuinely shared across application boundaries. Do not move backend domain logic here merely to make it look reusable.
- examples/: small platform-owned sample systems used for demonstrations and deterministic tests. User-registered projects are runtime data, not repository contents.
- infrastructure/: container, database, deployment, and observability configuration. RuoYi's Dockerfile and Compose definition are under infrastructure/docker/ and infrastructure/compose/.
- scripts/: maintained developer, build, verification, integration, and maintenance entry points. Local Compose commands use scripts/dev/compose.sh to anchor paths and the root .env; RuoYi fixture operations live under scripts/integrations/ruoyi/.
- tests/: cross-application end-to-end and system tests. Tests tightly coupled to a backend package remain with that package.
- docs/: product, architecture, API, development, testing, operations, and decision records.
- .claude/ and .github/: repository-level agent guidance and automation.

## Git and delivery rules

1. Use one Git repository and one canonical integration branch, main.
2. Do not create long-lived frontend/backend branches.
3. Deliver each user-visible vertical slice with its required frontend, backend, contracts, tests, and documentation in one commit whenever practical; that commit SHA is the independent acceptance target.
4. Keep each application independently buildable/testable through its own manifest and scripts, while retaining repository-level integration checks.
5. CI path filters may optimize jobs, but shared-contract or dependency changes must trigger all affected consumers. Path filters are not a substitute for dependency analysis.
6. Use Sparse Checkout only as an optional local working-tree optimization. It does not provide repository, history, or permission isolation.
7. Do not introduce Submodule or Subtree unless a component becomes independently versioned, permissioned, and maintained for a concrete reason.

## External systems under test: RuoYi

RuoYi is an external system under test and remains in its own upstream Git repository. This repository must not vendor, subtree-merge, or submodule the RuoYi source.

The platform repository may contain:
- Bootstrap, health-check, start/stop, and integration-test scripts.
- Docker build/Compose configuration that consumes an external checkout.
- A documented upstream repository URL and an explicit tested ref/commit.

The checkout belongs in the ignored workspace/cache .workspace/ruoyi, not tracked platform source. Integration tests must treat maintained RuoYi source as read-only.

The current fixture is pinned to 72973e0687b1aa371c942cc7d7727c2f4d5635ce from https://gitee.com/y_project/RuoYi-Vue.git, with springboot3 recorded as branch provenance. Bootstrap and runtime startup must verify this exact commit. A moving branch must never silently define the test baseline.

## Migration policy

- Migrate paths and update references without simultaneously renaming packages or changing business behavior.
- Preserve Git history where possible through normal Git moves (Git detects renames from content similarity).
- Update Docker build contexts, Compose file paths, Python packaging/test configuration, CI workflows, scripts, documentation, and Claude verification instructions in the same migration slice as the affected paths.
- Do not delete the old path until all references are updated and the standard verification workflow passes.
- Each migration slice is committed and independently verified before the next dependent slice.
- Do not create placeholder directories with no owned content.

## Current migration sequence

1. Establish this structure and the Monorepo decision record.
2. Move api-discovery/ to backend/quality-engine/, preserving the Python package/import name.
3. Move Docker/Compose assets and organize RuoYi integration scripts; make the external checkout reproducible and pinned.
4. Classify existing documentation and scripts, updating all references.
5. Create apps/web/ when the V1 frontend implementation begins.

The migration is complete only when the standard verification workflow and the relevant real integration checks work from the new paths.

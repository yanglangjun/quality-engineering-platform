# Architecture Decisions

| Area | Decision | Authority |
|---|---|---|
| Product | QEP is the only product and owns all business semantics | [Product Specification](../PRODUCT_SPECIFICATION.md) |
| Business inputs | Confirmed requirement snapshot plus code-change Diff | [Product Specification](../PRODUCT_SPECIFICATION.md) |
| Persistence | PostgreSQL is the authoritative business database | [ADR-003](../architecture/ADR-003-postgresql-persistence-tooling.md) |
| Execution | qe-monitor is QEP's internal execution engine | [Architecture](../architecture/ARCHITECTURE.md) |
| Verification | Claude Code derives verification scope and executes local checks | [Product Specification](../PRODUCT_SPECIFICATION.md) |
| Deterministic tests | GitHub Actions runs repeatable automated checks | [Development Guide](../development/DEVELOPMENT.md) |
| CI handoff | Automatic independent verification is dispatched only after authoritative success of all required CI checks for the exact target SHA | [ADR-004](ADR-004-ci-gated-independent-verification.md) |
| Isolation | Each run uses an exact-SHA isolated workspace | [ADR-002](ADR-002-stable-and-sandbox-environments.md) |
| Acceptance | Only the user makes the final acceptance decision | [PRD](../PRD.md) |

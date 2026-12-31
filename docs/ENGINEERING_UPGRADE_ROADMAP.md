# Engineering Upgrade Roadmap

> This roadmap has been superseded by the integrated architecture modernization approved on 2026-12-31.

The former strictly serial Stage 2 PostgreSQL migration → Stage 3 legacy HTML completion → Stage 4 frontend migration plan is no longer the active delivery sequence.

The adopted plan coordinates:
- PostgreSQL as the independent authoritative platform business database, including migration from the SQLite Project Registry and JSON/JSONL business repositories;
- an independent React + TypeScript + Vite frontend under this repository's `frontend/` directory;
- Commit-Driven System Testing and Feature-oriented Acceptance Testing;
- evidence-backed findings and diagnostics;
- gradual Worker/Runtime expansion after the first reliable single-node execution slice.

The old `backend/quality-engine/src/api_discovery/web/` UI is frozen as historical/reference implementation. It is not the official frontend target and will be retired only after React workflow migration is accepted.

The detailed binding roadmap, architecture decisions, stage gates and release guardrails are maintained in:

- [Integrated Architecture Implementation Roadmap](architecture/IMPLEMENTATION_ROADMAP_AND_DOMAIN_DECISIONS.md)
- [Implementation Task Breakdown](architecture/IMPLEMENTATION_TASK_BREAKDOWN.md)
- [Frontend Architecture](architecture/FRONTEND_ARCHITECTURE.md)
- [PostgreSQL Migration Plan](architecture/POSTGRESQL_MIGRATION_PLAN.md)
- [Quality Domain and Data Architecture](architecture/QUALITY_DOMAIN_AND_DATA_ARCHITECTURE.md)
- [Storage Migration Baseline](STORAGE_MIGRATION_BASELINE.md)

These documents supersede the previous stage ordering. Historical Stage 1/1B acceptance records remain historical evidence and are not invalidated.

# ADR-001: Use a Monorepo for the Quality Engineering Platform

- Status: Accepted
- Date: 2026-12-29
- Decision owners: Project owner

## Context

The repository is evolving from a Python backend foundation into one user-facing quality engineering product. Its frontend, backend, AI workflows, API contracts, tests, infrastructure, scripts, and documentation must evolve together.

A planned product increment commonly changes several of these areas at once. Each vertical slice is required to be delivered in one commit and independently accepted against an exact commit SHA. The current workflow uses `main` as the canonical integration line and a separate read-only verification agent.

RuoYi is a real external system under test. It has its own upstream lifecycle and is not part of the platform product source.

## Decision

Adopt a folder-partitioned Monorepo as the primary Git management model.

- Keep platform frontend, backend, shared contracts, examples, infrastructure, scripts, tests, and documentation in this repository.
- Use `main` as the single canonical integration branch; do not use long-lived frontend/backend branches.
- Keep frontend and backend in separate buildable project directories, but deliver cross-cutting user workflows atomically in the same commit.
- Use Sparse Checkout only when a developer needs a smaller local working tree; it is optional and does not create project or permission isolation.
- Keep RuoYi in its own upstream repository. The platform repository stores only integration scripts and configuration and retrieves a pinned external revision for reproducible tests.

## Alternatives considered

### Git Submodule

Rejected for the current platform frontend/backend because it would split a single product slice across multiple commits and require coordinated submodule pointer updates. RuoYi does not need to be embedded as a submodule because scripts can retrieve its pinned source.

### Git Subtree

Rejected because no platform component currently needs bidirectional history synchronization with an independently maintained repository. It would add synchronization complexity without improving the required delivery workflow.

### Sparse Checkout as the primary model

Rejected as a project-organization strategy. It is a working-tree optimization over the same Monorepo, not an alternative repository boundary or permission model.

### Long-lived frontend/backend branches

Rejected because they create divergent integration states and make cross-layer feature acceptance harder. Short-lived task branches are not part of the current agreed workflow; integration remains on `main`.

## Consequences

Positive:
- A single commit can represent a complete frontend/backend/API/test/documentation slice.
- One SHA is sufficient to identify the exact state for independent acceptance.
- Cross-layer refactors and contract changes can be atomic.
- A single clone provides the platform source and standard verification workflow.

Trade-offs:
- Repository-level permissions are shared.
- CI must understand affected paths and dependencies.
- The repository may grow; optional partial clone/Sparse Checkout can reduce local working-tree cost.
- Directory boundaries and per-project build/test entry points must be maintained deliberately.

## Guardrails

- Do not extract a package or create an additional repository without a concrete independent release, ownership, permission, or reuse requirement.
- Do not place user-registered project source in `examples/`; examples are maintained fixtures only.
- Do not vendor or submodule RuoYi source.
- Pin the external RuoYi commit used by reproducible integration acceptance.
- Path-based CI optimization must preserve dependent consumer checks.

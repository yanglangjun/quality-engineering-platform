# Architecture Rules

## Product boundary

The MVP covers backend source-driven API quality engineering only. UI automation, browser automation, mobile automation, frontend testing, runtime traffic discovery, LLM discovery, and requirements-only analysis are out of scope.

## API Discovery boundary

- Keep the discovery core language- and framework-independent.
- Put source-language/framework parsing in adapters.
- Java Spring MVC is the first real adapter.
- FastAPI and Laravel are future placeholders, not current implementation targets.
- OpenAPI/document discovery is a separate future source adapter.
- Adapters inspect source; they do not build or execute the target application.

## Canonical domain concepts

The agreed core concepts include `ProjectDescriptor`, `ApiAsset`, `DiscoveryResult`, and `Evidence`. Preserve a normalized API asset contract across adapters.

Keep these concerns distinct:
- endpoint and operation identity
- parameter binding
- DTO/object schema and field constraints
- security/authentication/permissions
- lifecycle/deprecation
- source evidence and confidence
- test design and execution policy

Do not put first-class domain concepts solely in a generic metadata dictionary.

## Evidence and uncertainty

Every extracted fact should retain its source location and extraction evidence where feasible. Distinguish confirmed facts from unknown or inferred values. Never fabricate permission rules, deprecation reasons, replacements, parameter constraints, or response schemas.

## Lifecycle

- Initial lifecycle states: `active`, `deprecated`.
- Source annotations/documentation such as Java `@Deprecated` or Javadoc `@deprecated` may support deprecation.
- HTTP `DELETE` is a request method, not a lifecycle state.
- Discovery preserves deprecated assets; execution and quality-gate policy decide whether to run them.
- Detecting APIs removed between revisions requires revision comparison; a single source snapshot cannot prove a deleted API existed.

# API Discovery Development Plan

## Confirmed scope

The first release implements the language-agnostic discovery core and a Java Spring MVC source adapter for the checked-out RuoYi SB3 project. Python FastAPI, PHP frameworks and OpenAPI document adapters are extension points only.

## Phases and acceptance

### P0 — Architecture contract
- Package layout and dependency configuration.
- Technology-neutral project, API asset, discovery result and evidence models.
- Adapter protocol and canonical model documentation.

### P1 — Core framework
- Adapter registry and dispatcher.
- Explicit failure for unsupported or ambiguous adapter selection.
- Normalization boundary and unit tests.

### P2 — Java Spring MVC adapter
- Read-only discovery of controller mappings, HTTP methods, method names and permission annotations.
- Source file/line evidence and confidence/warnings.
- No execution or importing of target project code.

### P3 — Verification
- Unit tests for annotation/path parsing.
- Integration scan against local RuoYi checkout.
- Compare discovered results with the manually reviewed API inventory.

### P4 — CLI and output
- CLI entry point, JSON serialization and schema validation.
- Clear exit codes and actionable error messages.

### P5 — Documentation and delivery
- Usage and architecture docs, test evidence and GitHub commits.

## Completion criteria

A user can install the package, scan RuoYi source, receive a structured API inventory, inspect evidence for each result, and run automated tests for the discovery tool itself.

## Scope guard

No FastAPI/PHP/OpenAPI parser, UI automation, requirement parser, LLM-based discovery, runtime traffic discovery or test execution engine is included in this delivery.

# Canonical API Asset Specification

## Core objects

- ProjectDescriptor: project identity, source path, language/framework hints, optional framework version and source revision.
- ApiAsset: one logical operation, project identity, source metadata, security information, parameters, evidence and confidence.
- DiscoveryResult: one discovery run, including adapter, status, assets, warnings, errors and timestamps.
- Evidence: traceable source location, extraction method, optional line range, symbol and excerpt.

## Modeling rules

- An endpoint may expose multiple HTTP methods; methods are uppercase and deduplicated.
- Paths are absolute and begin with /.
- Authentication state is tri-state: true, false, or null for unknown.
- Permission requirements are distinct from authentication requirements.
- Evidence is attached to the asset and, where appropriate, to security conclusions.
- Confidence is high, medium or low; it describes extraction certainty, not API quality.
- api_id must be deterministic within a project and independent of source line numbers.
- Adapter-specific facts must not become mandatory shared fields.

## Initial limitations

Request/response schemas, API version lineage, deprecation and requirement traceability are deferred until a concrete downstream use case requires them.

# API Discovery

Language-agnostic API discovery package. Framework-specific discovery logic lives in adapters; downstream components consume canonical API assets.

## Status

- Core project, asset, evidence and discovery models: implemented.
- Adapter protocol, registry, dispatcher and normalization boundary: implemented.
- Java Spring MVC adapter: next stage.
- FastAPI, PHP and OpenAPI adapters: extension points only, not implemented.

## Development

    python -m pip install -e ".[dev]"
    pytest

Adapters inspect target source or API descriptions as read-only input. They must never execute target application code.

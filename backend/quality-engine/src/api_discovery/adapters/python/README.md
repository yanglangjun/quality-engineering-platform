# Python adapters

The initial Python quality-asset adapter supports source-only discovery for **FastAPI + Pydantic**.

- fastapi_scanner.py parses FastAPI route decorators and Pydantic BaseModel declarations with Python's standard-library AST.
- It emits the shared API/schema/evidence models and revision-aware relationships used by the Java adapter pipeline.
- It never imports or executes the target project.
- Django, Flask, OpenAPI ingestion, and runtime introspection are not supported by this adapter yet.

See [Python FastAPI Scanner Specification](../../../../../../docs/development/PYTHON_FASTAPI_SCANNER_SPECIFICATION.md) for the supported syntax and limitations.

# Python FastAPI and Pydantic Scanner Specification

**Status:** Initial implementation  
**Scope:** Source-only discovery for Python FastAPI route declarations and Pydantic BaseModel schemas.

## 1. Purpose and architecture

The Python adapter follows the API Discovery architecture: framework-specific parsing stays inside the adapter, while results use the shared ApiAsset, ObjectSchema, FieldSchema, SchemaRelationship, and Evidence models. The existing quality-asset snapshot, persistence, and diff services remain technology-neutral.

The scanner uses Python's standard-library ast parser. It reads source files as text and never imports target modules, executes application code, invokes build scripts, starts an ASGI server, or contacts external services.

## 2. Supported project stack

- Language: Python.
- Framework: FastAPI.
- Request/response schema convention: Pydantic BaseModel.
- Source extensions: .py.

Django, Flask, OpenAPI ingestion, arbitrary Python web frameworks, and runtime route introspection are not included in this increment. Project registration may expose more technologies than the quality-asset scanner currently supports.

## 3. API route discovery

The first increment recognizes function decorators using FastAPI route methods get, post, put, patch, delete, options, head, and api_route. Literal route paths and literal methods lists are required. Each discovered route records HTTP methods, path, function name, module/controller label, source revision, and source evidence.

Function parameters are classified conservatively:
- A name present in a literal {path_parameter} route segment is a path parameter.
- Explicit FastAPI Path, Query, Header, Cookie, Body, Form, and File helpers determine the binding location.
- A non-scalar annotation is treated as a request body candidate.
- Other scalar parameters are treated as query parameters.
- Requiredness is based on the presence of a Python default value; framework-specific sentinel edge cases may remain unresolved.

A literal response_model decorator argument takes precedence over the function return annotation. Authentication and authorization are not inferred from dependency names or arbitrary dependency callables; security remains unknown unless explicit supported semantics are added in a later specification.

The implementation recognizes local APIRouter(prefix=...) declarations and same-module include_router(..., prefix=...) declarations as static prefix hints. Dynamic prefixes, cross-module router composition, conditional registration, and runtime-generated routes are outside the initial guarantee.

## 4. Pydantic schema discovery

Classes directly inheriting from BaseModel are schema candidates. The scanner extracts annotated fields, simple declared defaults, Field(...) defaults, literal Field constraints, descriptions, aliases, and source evidence. Parent model references are retained for inheritance projection.

The first increment recognizes common Field constraints: gt, ge, lt, le, multiple_of, min_length, max_length, pattern, regex, min_items, and max_items. Optional/union-with-None annotations are marked nullable when their syntax establishes it. Unknown type expressions remain unknown rather than being evaluated.

The scanner does not execute default_factory, resolve arbitrary imported aliases or dynamic validators, infer all Pydantic v1/v2 configuration semantics, or claim exact runtime JSON serialization behavior.

## 5. Relationships and versioning

The Python relationship pass links API request parameters and response models to uniquely resolvable Pydantic schemas, links nested model field types, and computes inherited effective schema views while preserving declared schemas. Ambiguous or unresolved references are not guessed.

All output is passed to the existing immutable revision-bound snapshot builder. API/schema snapshots are compared through the existing deterministic diff engine; no Python-specific persistence format is introduced.

## 6. Safety and deterministic behavior

- Parse source only; never import or execute target code.
- Skip virtual environments, VCS metadata, caches, build output, and distribution directories.
- Sort file and asset traversal for stable output.
- Attach source path, line range, symbol, extraction method, and bounded excerpt to evidence.
- Treat syntax errors and unsupported dynamic constructs as unavailable source facts, not reasons to execute the target project.
- Preserve unknown security, validation, and serialization semantics.

## 7. Acceptance

- A FastAPI route with path, request-body, and response-model declarations produces a canonical API asset.
- Pydantic fields, defaults, nullability, constraints, and evidence are represented in canonical schemas.
- API request/response and nested model relationships resolve to reusable schema assets.
- A source revision produces an immutable quality-asset snapshot.
- A later Pydantic contract change produces a structured snapshot diff.
- Invalid source files and virtual-environment directories do not crash or pollute discovery.
- Existing Java/Spring MVC discovery behavior remains unchanged.

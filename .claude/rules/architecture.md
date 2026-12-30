# Verification Scope and Architecture Facts

This file provides read-only context for validation. It does not authorize implementation changes.

## Product scope

The MVP is backend source-driven API quality engineering. UI/browser/mobile automation, frontend testing, runtime traffic discovery, LLM discovery, and requirements-only analysis are out of scope.

## API Discovery architecture

- API Discovery is a standalone Python package under `backend/quality-engine/`.
- Core domain contracts are language/framework agnostic.
- Language/framework-specific source inspection belongs in adapters.
- Java Spring MVC is the first implemented adapter.
- FastAPI and Laravel are future extension points only.
- OpenAPI/document discovery is a separate future adapter category.
- Discovery adapters inspect untrusted source files read-only. They must not execute target code or project build scripts.
- Discovery, test design, test execution, and quality-gate policy are separate concerns.
- Preserve evidence for extracted facts; do not infer unsupported permissions, deprecation reasons, replacements, or schema constraints.

## API lifecycle facts

- Initial lifecycle values are `active` and `deprecated`.
- Java `@Deprecated` or Javadoc `@deprecated` can be evidence of deprecation.
- HTTP `DELETE` is an HTTP method, not a deprecation state.
- Discovery preserves deprecated API assets; execution policy decides whether to execute them.
- A single source snapshot cannot prove an API was deleted in a prior revision.

## Known RuoYi validation baseline

The local read-only fixture is expected at `.workspace/ruoyi`.

The manually verified `SysUserController` baseline contains 13 controller methods and 14 API endpoints. The `getInfo` method maps to two separate endpoints:

- GET `/system/user/list`
- POST `/system/user/export`
- POST `/system/user/importData`
- POST `/system/user/importTemplate`
- GET `/system/user/`
- GET `/system/user/{userId}`
- POST `/system/user`
- PUT `/system/user`
- DELETE `/system/user/{userIds}`
- PUT `/system/user/resetPwd`
- PUT `/system/user/changeStatus`
- GET `/system/user/authRole/{userId}`
- PUT `/system/user/authRole`
- GET `/system/user/deptTree`

DTO validation must eventually account for inherited fields, getter-level validation annotations, and Jackson read/write behavior.

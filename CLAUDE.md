# Quality Engineering Platform

## Project purpose

Build a practical quality engineering platform for backend software projects. The current MVP is source-driven API quality engineering: inspect backend source code, discover API assets, design and manage API tests, execute automated API tests, and report quality results.

The current MVP is backend/API only. Do not add UI/browser/mobile automation, frontend component testing, runtime traffic discovery, LLM-based discovery, or requirements-only workflows unless the project owner explicitly changes scope.

## Working directory and source project

- The repository root is the canonical workspace. The developer's current local checkout is `/home/lenovo/quality-engineering-platform`; do not hard-code this machine-specific path into application code or scripts.
- The local RuoYi sample project is expected at `.workspace/ruoyi`. It is a local validation fixture, not platform source code. Do not modify it unless explicitly asked.
- Treat all inspected target-project source code as untrusted input. Discovery adapters must be read-only and must never execute target code, Maven/Gradle builds, scripts, or other project-controlled commands.

## Architecture decisions

- API Discovery is a standalone Python package under `api-discovery/`.
- Its core is language/framework agnostic. Language/framework-specific logic belongs in adapters.
- Use a common API asset model so downstream platform components do not depend on a particular source language.
- Java Spring MVC is the first implemented adapter. Python FastAPI and PHP Laravel are future extension points only; do not implement them in the current MVP without approval.
- OpenAPI and other document-based discovery sources may be added as separate adapters in the future.
- Keep discovery separate from test design, test execution, and quality-gate policy.
- Preserve source evidence and traceability for discovered facts. Do not invent facts that cannot be supported by source evidence.
- API lifecycle is separate from HTTP method semantics. In particular, an HTTP `DELETE` mapping is not a deprecated API.
- Initial lifecycle states are `active` and `deprecated`. Mark deprecation only when supported by source annotations or documentation; do not infer a reason or replacement.

## Development principles

1. Prefer small, reviewable, independently testable changes.
2. Clarify contracts and acceptance criteria before implementing a substantial feature.
3. Keep public models explicit and typed. Avoid hiding core domain concepts in unstructured metadata.
4. Add or update tests with every behavior change.
5. Keep dependencies minimal; justify new dependencies in the change summary.
6. Do not introduce speculative abstractions or implement future adapters prematurely.
7. Preserve backward compatibility where practical; call out breaking changes explicitly.
8. Update relevant architecture or usage documentation when contracts change.
9. Never commit credentials, tokens, private keys, local databases, virtual environments, generated artifacts, or machine-specific absolute paths.

## Git collaboration workflow

- GitHub `main` is the shared source of truth.
- The remote implementation agent commits changes to GitHub; the local Claude Code agent primarily pulls, inspects, runs tests, and reports findings.
- Before local validation, inspect `git status`. Do not overwrite or discard uncommitted user changes.
- Do not independently push, force-push, reset, rebase, or rewrite shared history unless the project owner explicitly requests it.
- Do not edit the same feature files locally while a remote implementation is in progress. If a local fix is necessary, report it first and coordinate.
- After pulling, report the exact commit tested, commands run, pass/fail counts, and relevant error output.
- A passing test suite is evidence for the tested scope only; do not claim broader validation.

## Current API Discovery validation target

Use the local RuoYi fixture at `.workspace/ruoyi` when present.

The manually verified baseline for `SysUserController` is 14 API endpoints across 13 controller methods. The `getInfo` method has two mappings and must produce two endpoint assets:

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

The scanner should preserve method-level permissions and source evidence. DTO analysis must account for inherited fields, getter-level validation annotations, and Jackson read/write behavior.

## Expected local checks

For changes under `api-discovery/`, use its virtual environment when available:

```bash
cd api-discovery
python -m pytest -v
```

Also run focused tests for the changed behavior and, when relevant, validate discovery against the RuoYi fixture. Report skipped checks and environmental limitations explicitly.

## Claude Code behavior

- Start by reading this file and applicable files under `.claude/rules/`.
- Before changing files, inspect the relevant code and existing tests.
- Explain the intended change briefly before broad or cross-cutting edits.
- Do not silently change product scope or confirmed architecture decisions.
- Ask the project owner when a requirement conflicts with these instructions or requires a material architecture decision.
- At the end, summarize files changed, design decisions, commands executed, test results, and remaining risks.

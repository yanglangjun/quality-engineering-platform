# QEP Frontend Architecture

> Status: Adopted target architecture
> Location: `frontend/`
> Reference implementation and conventions: [AI Engineering Workspace](https://github.com/yanglangjun/ai-engineering-workspace)

## 1. Decision

QEP will own an independently built React frontend inside this repository at the root-level `frontend/` directory.

The frontend is a separate application within the monorepo. It has its own package manifest, dependency lockfile, TypeScript configuration, Vite configuration, build/test commands and CI checks. It communicates with the QEP backend through documented HTTP APIs.

The existing `backend/quality-engine/src/api_discovery/web/static/index.html` and HTML/JavaScript workflows are legacy. They remain in the repository as historical implementation and interaction reference during migration. They are not the official frontend target, must not receive new product workflows, and are not deleted until the React migration is accepted.

## 2. Technology baseline

The AEW repository's actual package baseline currently uses:

- React `^19.1.0`
- React DOM `^19.1.0`
- React Router DOM `^7.6.2`
- TypeScript `~5.8.3`
- Vite `^6.3.5`
- `@vitejs/plugin-react` `^4.5.0`

Its architecture document additionally approves the following frontend foundations:

- TanStack Query for server-state fetching, caching and mutations.
- shadcn/ui with Tailwind CSS and design tokens for shared UI components.
- Vitest for unit/component testing.
- Playwright for browser-level acceptance testing.
- Zustand only if a concrete cross-route client-state requirement emerges.

QEP should align to these versions/conventions and pin exact dependency resolution in its own lockfile. The current AEW `package.json` does not itself list every library in the architecture baseline; QEP must add only the dependencies needed for its implemented frontend foundation and validate their compatibility rather than blindly copying an unverified package manifest.

Node.js requirement should follow the validated Vite toolchain; the AEW quickstart currently specifies Node.js 20.19+ or 22.12+ and npm 10+.

## 3. Responsibilities and boundaries

### Frontend owns

- Application bootstrap, route composition, navigation, layouts and responsive interaction.
- Shared design tokens, components, forms, tables, dialogs and evidence viewers.
- Domain-oriented presentation modules for projects/commits, System Testing, Acceptance Testing, findings and reports.
- Typed API client/adapters and frontend view-model transformations.
- Client-side interaction state and server-state cache.
- Loading, empty, stale, unavailable, validation, conflict and error states.
- Frontend unit/component tests and browser acceptance tests.

### Backend owns

- Canonical domain entities and identifiers.
- Validation, business rules, state transitions and authorization.
- Task scheduling, execution, evidence ingestion and quality evaluation.
- PostgreSQL access and filesystem artifact access.
- Actor identity and audit history.
- Final approval for privileged or release-sensitive actions.

The browser must never connect directly to PostgreSQL, Docker Engine, Worker hosts, source workspaces or qe-monitor's privileged interfaces. Frontend route guards are usability controls, not security controls.

## 4. Suggested directory structure

Create directories when the first implementation needs them; do not add empty abstractions solely to match a diagram.

```text
frontend/
  package.json
  package-lock.json
  tsconfig.json
  vite.config.ts
  index.html
  src/
    app/                 # bootstrap and route composition
    core/                # cross-cutting frontend foundations
    layouts/             # application shell and layouts
    components/          # shared UI wrappers/components
    modules/
      projects/          # projects, repositories and commits
      system-testing/    # System Testing workflows
      acceptance/        # Features, criteria and acceptance
      findings/          # system findings and diagnostics
      evidence/          # evidence and report views
      execution/         # task/run status and execution history
    services/            # API clients and integration adapters
    types/               # API contracts and shared frontend types
    styles/              # global styles and design tokens
    tests/               # shared frontend test support
```

The backend remains under `backend/quality-engine/`. The legacy `backend/quality-engine/src/api_discovery/web/` remains frozen as reference until Stage 6 retirement.

## 5. API integration

- Use the backend's published API contract as the sole authority for endpoint paths and payload shapes.
- Keep transport details inside `services/`; do not issue ad hoc fetch calls from domain components.
- Keep API DTOs separate from UI view models when transformation is needed.
- Validate untrusted responses at appropriate boundaries.
- Handle network failures, timeouts, 401/403, 404, 409, 422 and 5xx responses explicitly.
- Preserve stable project, commit, task, run, scenario, Feature, criterion, finding and evidence identifiers.
- Do not synthesize authoritative state or infer missing fields.
- Treat push notifications as signals to reconcile with backend state; polling/refetch is acceptable for the first slices.

For local development, Vite may proxy `/api` to the QEP backend. The proxy target is configuration, not a hard-coded production endpoint. It must not expose database credentials or privileged backend secrets to browser code.

## 6. Domain navigation and status semantics

The application should make the two testing purposes explicit:

- **System Testing:** technical scope, selected checks, execution progress, technical observations, findings, diagnostic evidence and system-quality report.
- **Acceptance Testing:** Feature, Acceptance Criteria, business scenarios, criterion-level evidence, acceptance evaluation and human UAT decision.

Do not collapse task lifecycle, process execution status, test outcome, quality evaluation and human acceptance into one generic status.

At minimum, preserve the backend outcome vocabulary where applicable: PASS, FAIL, BLOCKED, SKIPPED, UNVERIFIED and REVIEW_REQUIRED. The frontend must not render BLOCKED/SKIPPED/UNVERIFIED as success.

AI-generated risk analysis or diagnosis must be visually distinguishable from observed facts, deterministic results and human-confirmed decisions.

## 7. Design system and accessibility

- Establish shared tokens for typography, spacing, color, border, radius, elevation and semantic status.
- Prefer shadcn/ui-owned source components and shared wrappers over ad hoc copies.
- Keep domain-specific components in their owning modules.
- Use semantic HTML, keyboard-operable controls, visible focus states and accessible labels.
- Support loading, empty, error, disabled, stale and permission-denied states.
- Keep dense technical evidence readable and navigable; do not make color the only status signal.
- Add specialist grids/charts/code viewers only when a real workflow requires them and document the dependency.

The repository owner performs manual review of visual hierarchy, responsive layout, interaction clarity and actual end-user usability.

## 8. Testing and CI

Required frontend commands should be independently runnable from `frontend/`:

- dependency installation from the committed lockfile;
- TypeScript type check;
- production build;
- Vitest unit/component tests;
- Playwright browser tests for accepted vertical slices.

CI should run deterministic frontend type-check/build/unit tests. Browser tests should use a controlled backend/test database and isolated fixtures. They must not target the stable QEP deployment.

The repository owner separately performs manual visual and interaction acceptance. Passing frontend CI does not imply visual acceptance.

## 9. Migration from legacy UI

Migration is workflow-based, not a blind file copy:

1. Inventory existing HTML screens, event handlers, API calls and user-visible states.
2. Map each retained workflow to a backend API contract and a React route/module.
3. Implement the new workflow against real backend behavior.
4. Verify API behavior, frontend tests and manual visual/interaction acceptance.
5. Mark the legacy workflow as superseded only after the React version is accepted.
6. Remove legacy UI code only in a separate accepted retirement change after all in-scope workflows are migrated.

Do not maintain two competing official frontends. During migration, the React frontend is the forward product target; the legacy UI is reference-only.

## 10. Non-goals

- No Next.js or frontend-owned backend/BFF unless a concrete requirement justifies it.
- No direct database access from the browser.
- No frontend ownership of quality domain rules.
- No copying AEW product modules or coupling QEP runtime to AEW.
- No premature global state library; Zustand is optional.
- No automatic stable deployment.

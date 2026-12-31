# QEP Frontend

Independent React frontend for Quality Engineering Platform.

## Requirements

- Node.js 20.19+
- npm 10+

## Local development

Run commands from this directory:

```bash
npm install
npm run dev
```

Vite proxies `/api` to the QEP backend. Set `QEP_API_TARGET` when the backend is not listening at `http://127.0.0.1:8765`.

## Build

```bash
npm run typecheck
npm run build
npm run preview
```

## Architecture

See [Frontend Architecture](../docs/architecture/FRONTEND_ARCHITECTURE.md). The backend owns domain rules and persisted truth. This frontend must consume documented API contracts and must not connect directly to PostgreSQL, Docker, Worker hosts or source workspaces.

The legacy HTML/JavaScript UI under `backend/quality-engine/src/api_discovery/web/` is reference-only during migration.

# Veritas AI Auditor

Veritas validates business PDF presentations against their source Excel spreadsheets: a worker
extracts values from both via Vertex AI (Gemini), matches them, and a React UI presents the
findings for review and audit.

## Architecture

Docker Compose services (`docker-compose.yml`):

| Service  | Image / build            | Role                                                |
|----------|--------------------------|-----------------------------------------------------|
| postgres | `pgvector/pgvector:pg16` | Data + per-session embeddings (`pgdata` volume)     |
| backend  | `backend/Dockerfile`     | FastAPI on :8008, `uploads` volume at /data/uploads |
| worker   | same image               | `python -m app.worker` — runs all AI/processing jobs |
| frontend | `frontend/Dockerfile`    | nginx on :3000, serves the SPA, proxies `/api`      |

Backend (`backend/app/`): `main.py` (app factory) · `core/` (config, security, logging) ·
`db/` (models, session) · `routers/` (one per domain: auth, admin, uploads, processing,
validation, audit, sessions, files, excel, meta) · `schemas/` (pydantic) ·
`services/` (ai/, audit/, storage, retention, excel_tiler) · `worker/` (queue, handlers).
Schema lives in `backend/alembic/versions/` (0001–0004).

Frontend (`frontend/src/`): `components/` (ui/ kit, Validation/, Dashboard/, Upload/,
Processing/, History/, Admin/, Auth/, Common/, Viewer/) · `services/api.js` · `hooks/` ·
`utils/` · `config/branding.js` · `theme/chartColors.js`.

## Run it

- Full stack: copy `.env.example` → `.env` (SECRET_KEY, POSTGRES_PASSWORD, ADMIN_* required),
  put the service-account key at `secrets/sa.json`, then `docker compose up --build`.
  App at http://localhost:3000. Admin is seeded from `ADMIN_USERNAME`/`ADMIN_INITIAL_PASSWORD`
  with a forced password change on first login.
- Local dev: `docker compose up -d postgres`; backend — copy `backend/.env.example` →
  `backend/.env`, then `uvicorn app.main:app --reload --port 8008` and `python -m app.worker`
  (each from `backend/`); frontend — `npm run dev` (vite proxies `/api` → :8008).
- Tests: backend `pip install -r requirements-dev.txt` then `pytest` from `backend/`
  (needs the compose postgres up; drops/recreates `veritas_test` each run).
  Frontend: `npm test` (vitest, pure-util suites).

## Key invariants

- AI calls happen only inside worker jobs — never in request handlers.
- PDF extraction and Excel embedding run as concurrent branches of one job (separate Vertex
  quota buckets); all worker progress writes go through the row-locked
  `services/session_progress.update_session_progress`, never a shared ORM session.
- Embeddings are per-session rows in pgvector; there is no global index. Retrieval always
  filters by `session_id`.
- Excel tiles are fixed 100×50, precomputed during processing into `tiles/` per session.
- History is one row per process: `GET /api/sessions` returns validation rows enriched with
  a derived `phase` from the latest `direct_audit` child; audit runs never list separately.
- Retention keeps the newest 10 sessions per user; deletion is files-first, then the row
  (FK cascade removes documents/embeddings/jobs). User-initiated delete works mid-process:
  the worker treats a vanished job row as cancellation (`JobCancelled`) and re-removes any
  files it wrote after the rmtree; auto-retention still skips sessions with active jobs.
- Alembic owns the schema — never `create_all`, never hand-rolled migrations.
- No secrets in the repo: config comes from env / `.env` files; `secrets/` is gitignored.

## Conventions

- Backend: router-per-domain in `app/routers/`; all config through `core/config.py`
  (`get_settings()`), no other env reads; pydantic schemas for request/response bodies.
- Frontend: Tailwind only (no CSS files beyond `index.css`); build every surface on the
  `components/ui/` kit; semantic tokens (`brand-`, `success-`, `warning-`, `error-`,
  `info-`, `accent-`) instead of raw palette names; branding strings only via
  `config/branding.js`; chart.js hexes mirror the tokens in `theme/chartColors.js`;
  errors/success via react-hot-toast (field-validation messages are the only inline errors).

## Gotchas

- Vertex quotas on fresh GCP projects are 5 RPM per base model; generation and embedding
  calls are RPM-throttled client-side (`GEN_REQUESTS_PER_MINUTE` / `EMBED_REQUESTS_PER_MINUTE`)
  with minute-spanning tenacity retries. Sustained 429s at the defaults mean lowering those.
- `secrets/sa.json` is mounted read-only at `/secrets/sa.json`; on Linux hosts
  `chmod 644 secrets/sa.json` so the non-root container user can read it.
- Windows dev: the filesystem is case-insensitive — never create case-variant paths
  (e.g. `validation/` next to `Validation/`); run compose via Docker Desktop.
- Before starting a new task, check that the remaining context window is enough for it;
  if not, ask the user to compact first. Warn when context is running low.

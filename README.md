# Veritas AI Auditor

Veritas validates business PDF presentations against their source Excel spreadsheets.
Upload one PDF and one or more Excel workbooks; a background worker extracts every value
from both via Vertex AI (Gemini 2.5 Pro), matches PDF values to Excel sources with
embedding search and fuzzy matching, and the web UI presents the findings — matched,
mismatched, formatting errors, unverifiable — for interactive review.

## Features

- AI extraction of PDF values (with coordinates) and full Excel workbooks
- Direct audit with per-finding reasoning, confidence, and Excel source links
- Interactive validation review with an in-browser PDF preview and tiled Excel viewer
  (handles 20k×200 sheets via on-demand 100×50 tiles)
- Session history: last 10 sessions per user, deep-linkable results
- Admin-managed users (bcrypt, rotating refresh tokens, login rate limiting,
  forced password change on first login)
- Restart-safe background jobs (Postgres-backed queue, dedicated worker container)

## Architecture

| Service  | Image / build            | Role                                                       |
|----------|--------------------------|------------------------------------------------------------|
| postgres | `pgvector/pgvector:pg16` | Application data + per-session embeddings (`pgdata` volume) |
| backend  | `backend/Dockerfile`     | FastAPI API on :8008; runs Alembic migrations + admin seed on start |
| worker   | same image as backend    | `python -m app.worker` — claims jobs, runs all AI processing |
| frontend | `frontend/Dockerfile`    | nginx on :3000 serving the built SPA, proxying `/api` to the backend |

Tech: FastAPI · SQLAlchemy 2 + Alembic · PostgreSQL 16 + pgvector · google-genai
(Vertex AI) · React 18 + Vite · Tailwind CSS · react-window.

## Prerequisites

- Docker + Docker Compose
- A GCP project with the Vertex AI API enabled and a service-account key
  (`roles/aiplatform.user`). The app boots without it, but document processing
  requires it.

## Quick start (Docker)

```bash
git clone <repo-url>
cd Veritas
cp .env.example .env          # fill in SECRET_KEY, POSTGRES_PASSWORD, ADMIN_*
mkdir -p secrets              # put your service-account key at secrets/sa.json
docker compose up --build
```

Open http://localhost:3000 and sign in with `ADMIN_USERNAME` / `ADMIN_INITIAL_PASSWORD`.
You will be asked to set a new password on first login. There is no self-signup;
the admin creates users at **Users → Create user**.

## Configuration

All configuration is environment-driven. Compose reads the root `.env`
(see `.env.example` for the full annotated list):

| Variable | Required | Purpose |
|----------|----------|---------|
| `SECRET_KEY` | yes | JWT signing key — the backend refuses to start without it |
| `POSTGRES_PASSWORD` | yes | Compose database password |
| `ADMIN_USERNAME` / `ADMIN_INITIAL_PASSWORD` | yes | Initial admin, seeded idempotently on startup |
| `GCP_PROJECT` | for AI | Vertex AI project; empty disables AI features |
| `GCP_SA_DIR` | no | Directory containing `sa.json` (default `./secrets`) |
| `GCP_LOCATION` / `GCP_EMBED_LOCATION` | no | Vertex regions (default `global` / `us-central1`) |
| `MAX_UPLOAD_MB` | no | Upload size cap (default 100) |

On Linux hosts, `chmod 644 secrets/sa.json` so the non-root container user can read it.

## Local development

```bash
docker compose up -d postgres          # the dev database

# Backend (Python 3.12)
cd backend
python -m venv venv && venv\Scripts\activate    # source venv/bin/activate on Unix
pip install -r requirements-dev.txt
cp .env.example .env                   # fill in SECRET_KEY etc.
alembic upgrade head
python -m app.scripts.seed_admin
uvicorn app.main:app --reload --port 8008
python -m app.worker                   # second terminal — required for processing

# Frontend
cd frontend
npm install
npm run dev                            # vite on :3000, proxies /api -> :8008
```

## Testing

```bash
# Backend — needs the compose postgres running; creates/drops a veritas_test DB
cd backend && pytest

# Frontend — pure-utility vitest suites
cd frontend && npm test
```

## API overview

All endpoints are JWT-authenticated except `/`, `/health`, and `POST /api/auth/login`.
Interactive OpenAPI docs at `http://localhost:8008/docs`.

| Router | Endpoints |
|--------|-----------|
| auth | login, refresh, logout, change-password, validate |
| admin | list/create users, patch (role, active), reset-password |
| uploads | `POST /api/upload/documents` (1 PDF + 1+ Excel: .xlsx/.xls/.xlsm) |
| processing | start comprehensive extraction (202 + job), poll status |
| validation | validation UI data, start direct audit (202 + job) |
| audit | audit status, audit results |
| sessions | last-10 history, detail, delete, preview page images |
| files | authenticated original-file download |
| excel | tiled viewer: sheet metadata + 100×50 cell tiles |
| meta | `/` service banner, `/health` |

## Project structure

```
├── docker-compose.yml
├── .env.example              # compose configuration template
├── backend/
│   ├── alembic/versions/     # 0001_baseline … 0004_embeddings
│   ├── app/
│   │   ├── main.py           # app factory
│   │   ├── core/             # config (pydantic-settings), security, logging
│   │   ├── db/               # SQLAlchemy models + session
│   │   ├── routers/          # one file per domain (10 routers)
│   │   ├── schemas/          # pydantic request/response models
│   │   ├── services/         # ai/ (Vertex client, audit, embeddings),
│   │   │                     # audit/ (excel, pdf, fuzzy), storage, retention, tiler
│   │   └── worker/           # Postgres-backed job queue + handlers
│   ├── requirements.txt      # runtime deps (requirements-dev.txt adds pytest/httpx)
│   └── tests/
└── frontend/
    └── src/
        ├── components/       # ui/ kit + feature folders (Validation, Dashboard, …)
        ├── services/         # api.js (axios), auth.js
        ├── hooks/  utils/    # Excel tile loading, cell refs, LRU cache
        ├── config/branding.js
        └── theme/chartColors.js
```

## Notes

- The schema is owned by Alembic; migrations run automatically in the container
  entrypoint before the API starts.
- Old sessions beyond the newest 10 per user are deleted automatically
  (files first, then rows — cascades remove documents, embeddings, and jobs).
- Contributor guidance for AI-assisted development lives in [CLAUDE.md](CLAUDE.md).

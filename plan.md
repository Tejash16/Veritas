# Veritas Production-Hardening Plan

Phased plan to bring Veritas AI Auditor to company standards and deploy it on company infrastructure with Docker, Postgres, proper auth, Vertex AI (GCP project `docrack-veritas`), session history, a rewritten Excel viewer, and a professional UI.

**End state:** Docker Compose on the company server (nginx-served frontend, backend + worker containers, Postgres 16 + pgvector), Gemini via Vertex AI service account, admin-managed users with bcrypt + refresh tokens, DB-backed job queue that survives restarts, per-session pgvector embeddings (FAISS removed), on-demand Excel tiles, last-10 session history per user, ~10 concurrent users.

**Ground rules**
- Phases run strictly in order; each is independently shippable and verified before the next starts.
- Fresh-start data policy: existing `veritas.db` / `uploads/` hold only demo data — no data migration anywhere.
- Dependencies are added in the phase that needs them; unused ones removed in Phases 1 and 8.

## Phase order and dependencies

| # | Phase | Depends on | Why this order |
|---|-------|-----------|----------------|
| 1 | Backend restructure + settings + urgent security fixes | — | Everything later touches routers/services; refactor first so later diffs are small. No schema changes yet. |
| 2 | Docker Compose + Postgres/pgvector + Alembic + nginx | 1 | Auth tables (P3), jobs table (P4), vector column (P5) all need Postgres + Alembic. nginx same-origin kills CORS/hardcoded-URL problems. |
| 3 | Auth overhaul + admin user management | 2 | New tables need Alembic on Postgres; later phases add authed endpoints that need the final auth dependency. |
| 4 | DB-backed job system + worker container | 2, 3 | AI rewrite (P5) runs inside jobs, so job infrastructure must exist first. |
| 5 | Vertex AI (google-genai) + pgvector embeddings | 2, 4 | Embeddings table needs pgvector; AI calls execute in the worker. |
| 6 | Session history + retention + frontend correctness fixes | 3, 5 | Retention deletes embedding rows, so the vector schema must be final. |
| 7 | Excel viewer rewrite (server tiles + on-demand client) | 3, 4 | Tile endpoints need final auth; tile precompute runs in the processing job. |
| 8 | UI redesign + UI kit + CLAUDE.md rewrite + final cleanup | all | Restyle screens whose behavior is already correct; prune deps/docs last. |

---

## Phase 1 — Backend restructure, central config, urgent security fixes

**Goal:** Split the 991-line `backend/app/main.py` into routers/services with `pydantic-settings` config; close the worst security holes that need no schema change. Still SQLite, runs locally exactly as before. **No route paths or response shapes change.**

### New backend layout
```
backend/app/
  main.py                # app factory only: create_app(), include routers, lifespan
  core/config.py         # pydantic-settings Settings (single source of truth)
  core/security.py       # token creation/verification, get_current_user, require_admin
  core/logging.py        # structlog setup
  db/session.py          # engine, SessionLocal, get_db (rollback on exception)
  db/models.py           # SQLAlchemy models (moved from database.py)
  routers/               # auth.py, uploads.py, processing.py, validation.py,
                         # audit.py, excel.py (moved from app/api/), files.py (NEW)
  schemas/               # pydantic request/response models
  services/ai/           # enhanced_ai_service.py moves here (rewritten in P5)
  services/audit/        # excel_analysis.py, pdf_analysis.py, fuzzy_matching.py
  services/storage.py    # NEW: save_upload(), resolve_document_path(), path safety
backend/tests/           # conftest.py, test_smoke.py (pytest + httpx TestClient)
```

### Key changes
1. `core/config.py`: `SECRET_KEY` **required, no default** (app refuses to start without it), `DATABASE_URL`, `UPLOAD_DIR` (resolved absolute), `MAX_UPLOAD_MB=100`, `CORS_ORIGINS` (list, default empty), token settings. Delete all `decouple.config()` calls.
2. Remove the unauthenticated `app.mount("/uploads", StaticFiles(...))`. Add `routers/files.py`: `GET /api/files/{document_id}` — Bearer auth, DB path lookup, session-ownership check, `FileResponse`.
3. Secure `excel.py` (→ `routers/excel.py`): auth on both endpoints; resolve files via DB `Document` lookup (kills the path traversal — never join user input into paths); use `settings.UPLOAD_DIR` (kills the hardcoded `backend/uploads`); interim hard cap on requested range size (full tile redesign in P7).
4. Upload hardening: chunked async writes (1 MB reads), reject > `MAX_UPLOAD_MB`, magic-byte validation (`%PDF` / PK zip), store under `UPLOAD_DIR/{session_id}/`.
5. Quick fixes: patch the `_json_recovery_strategies` / `_get_fallback_structure` AttributeError in `enhanced_ai_service.py` with a safe fallback; normalize the `excel_values` int-vs-list confusion to `{"count": int, "values": list}` everywhere; `get_db()` rollback on exception; `check_same_thread` only for sqlite URLs; store `asyncio.create_task` refs in a module-level set (GC mitigation until P4).
6. requirements prune #1: remove `python-jose`, `PyPDF2`, `requests`, `prometheus-client`; add `pytest`, `httpx`. Keep `bcrypt`/`passlib` (used in P3) and `aiofiles` (now used).

### Verify
`pytest backend/tests` green; full upload → process → validate → audit run locally; `/uploads/...` static URLs 404 while previews/viewer work via `/api/files`; oversize upload rejected; unauthenticated `/api/excel/meta` → 401.

---

## Phase 2 — Docker Compose, Postgres + pgvector, Alembic, nginx

**Goal:** Fully containerized stack; DB and uploads leave the repo; frontend calls `/api` relatively; Alembic owns the schema from scratch. **SQLite support dropped entirely** (dev also uses compose Postgres).

### Files to create
`docker-compose.yml` (root), `backend/Dockerfile` (multi-stage python:3.12-slim; builder stage with gcc for python-Levenshtein), `backend/alembic.ini` + `alembic/` + `versions/0001_baseline.py`, `frontend/Dockerfile` (node:20-alpine build → nginx:1.27-alpine), `frontend/nginx.conf`, root `.env.example` (replaces backend/.env.example's duplicated entries).

### Compose services
- **postgres**: `pgvector/pgvector:pg16`, named volume `pgdata` (bind mounts break on Windows), healthcheck `pg_isready`.
- **backend**: `uvicorn app.main:app --workers 2`, volume `uploads:/data/uploads`, entrypoint runs `alembic upgrade head` first, healthcheck `/health`, `depends_on: postgres healthy`.
- **frontend**: nginx serving the built SPA; `location /api/ { proxy_pass http://backend:8008; }`, `try_files $uri /index.html`, `client_max_body_size 100m`, `proxy_read_timeout 300s`.
- Env: `UPLOAD_DIR=/data/uploads`, `DATABASE_URL=postgresql+psycopg://...@postgres:5432/veritas`. Add `psycopg[binary]`, `alembic`, `pgvector` deps.

### Alembic `0001_baseline` (fresh start, real FKs with `ondelete="CASCADE"`)
- `users(id, username UNIQUE, password_hash, role CHECK IN ('admin','auditor'), is_active DEFAULT true, must_change_password DEFAULT false, created_at, last_login_at)`
- `audit_sessions(id UUID PK, user_id FK, kind CHECK IN ('validation','direct_audit'), status, progress INT, result JSONB, error TEXT, created_at, updated_at)` — **unifies** `EnhancedUploadSession` + `DirectAuditSession` (makes history trivial).
- `documents(id UUID PK, session_id FK CASCADE, kind CHECK IN ('pdf','excel'), original_filename, stored_path, size_bytes, content_type, created_at)`
- `CREATE EXTENSION IF NOT EXISTS vector;`
- Delete the old hand-rolled migration + default-user seeding from `database.py`.

### Frontend cutover
- `api.js` → `import.meta.env.VITE_API_BASE_URL || '/api'`; fix the currently-dead vite proxy to target `http://localhost:8008` for local dev.
- Backend CORS middleware only when `CORS_ORIGINS` non-empty (dev); empty in production (same-origin via nginx).
- Untrack/ignore `backend/veritas.db` and `backend/venv/`.

### Verify
Clean-clone `docker compose up --build`: healthchecks green, migrations apply, full audit flow through `http://<host>:3000` with zero CORS; `down`/`up` retains data (volumes); no DB/upload writes inside the repo tree.

---

## Phase 3 — Auth overhaul and admin-managed users

**Goal:** bcrypt, refresh tokens, rate-limited login, no self-signup, admin user management, forced password change, demo users gone.

### Backend
- Hashing: passlib `CryptContext(schemes=["bcrypt"])`; reject passwords > 72 bytes.
- Tokens: access JWT 30 min (`sub`, `role`, `exp`); opaque refresh token (`secrets.token_urlsafe(43)`) stored **hashed**, 7-day expiry, rotated on every use, revoked on logout/password change (change-password returns a fresh pair so the active session survives).
- Alembic `0002_auth`: `refresh_tokens(id, user_id FK CASCADE, token_hash UNIQUE, expires_at, revoked_at, created_at)`; `login_attempts(id, username, ip, success, created_at)` indexed `(username, created_at)`.
- Rate limiting: DB-backed (multi-worker safe, no Redis): ≥10 failures/username/15 min → 429; ≥30/IP/15 min → 429. Prune old rows opportunistically (1-in-50 logins).
- Endpoints: `POST /api/auth/login` (returns `must_change_password`), `POST /api/auth/refresh`, `POST /api/auth/logout`, `POST /api/auth/change-password`.
- Admin (`routers/admin.py`, `require_admin`): `GET/POST /api/admin/users`, `PATCH /api/admin/users/{id}` (is_active, role), `POST /api/admin/users/{id}/reset-password` (temp password → forced change).
- Seeding: idempotent `app/scripts/seed_admin.py` from `ADMIN_USERNAME`/`ADMIN_INITIAL_PASSWORD` env, run in the entrypoint after migrations, seeded with `must_change_password=true`. **Delete demo/admin/auditor hardcoded users permanently.**
- All routers use `get_current_active_user` (rejects `is_active=false`).

### Frontend
- Fix `auth.js` discarding `error.status` (currently makes App.jsx's token-cleanup branch unreachable — stale tokens are never removed).
- Axios 401 response interceptor: one refresh attempt, queue concurrent requests during refresh; on failure clear storage → login.
- New pages: forced `/change-password`, admin-only `/admin/users`.

### Verify
pytest: refresh rotation, replayed-refresh rejected, lockout after 10, inactive rejected, non-admin 403. Manual: seeded admin → forced change → create auditor → auditor runs a full audit; disabled user blocked.

---

## Phase 4 — DB-backed job system, worker container, previews-to-files, slim status APIs

**Decision:** Postgres jobs table + dedicated worker container (not arq/Redis) — Postgres is already present; `FOR UPDATE SKIP LOCKED` gives safe claiming across processes; restart-survival is free; no extra service needed for ~10 users.

### Schema — Alembic `0003_jobs`
`jobs(id UUID PK, session_id FK CASCADE, type, payload JSONB, status DEFAULT 'queued', attempts, max_attempts DEFAULT 2, locked_by, locked_at, heartbeat_at, run_after DEFAULT now(), error, created_at, updated_at)`; index `(status, run_after)`.

### Worker (`app/worker/`)
- `python -m app.worker`: claim via `UPDATE ... WHERE id = (SELECT id ... FOR UPDATE SKIP LOCKED) RETURNING *`; poll 1 s idle; `asyncio.Semaphore(2)` concurrent jobs; heartbeat every 15 s; reaper requeues `running` jobs with stale heartbeat (> 5 min) while `attempts < max_attempts`, else fails them.
- `handlers.py`: `process_comprehensive`, `direct_audit` — bodies moved from main.py; CPU-bound Excel parsing via `asyncio.to_thread`; `ProcessPoolExecutor(max_workers=2)` explicit; short-lived DB sessions, never hold a transaction across a Gemini call.
- Compose: `worker` service, same image, `command: python -m app.worker`.

### API changes
- Start endpoints → INSERT job row, return `202 {job_id}`.
- Status endpoints return **only** `{status, progress, error}` (they currently ship multi-MB result blobs); full results only via `validation/data` / `audit/results` once complete.
- Preview rendering moves into the processing job: PNGs written to `UPLOAD_DIR/{session_id}/previews/page_{n}.png`; new authed `GET /api/sessions/{session_id}/preview/{page}`; `GET /api/validation/data` (currently renders every PDF page as base64 inline, blocking the event loop) returns page count + URLs only.

### Frontend
- Preview canvas loads images via axios blob + object URL instead of base64-in-JSON.
- Both polling loops (7 s upload / 10 s audit) get max-attempt timeouts (~10 min) + a terminal error UI.

### Verify
Restart worker mid-job → requeued and completes; kill worker → job fails after the reaper window and the frontend shows an error (not an infinite spinner); status responses < 1 KB; two users' simultaneous audits both complete; no base64 PNGs in the DB.

---

## Phase 5 — Vertex AI (google-genai) + pgvector embeddings (FAISS removed)

### GCP setup (manual checklist, before implementation)
```
gcloud projects create docrack-veritas
gcloud config set project docrack-veritas
gcloud services enable aiplatform.googleapis.com
gcloud iam service-accounts create veritas-backend
gcloud projects add-iam-policy-binding docrack-veritas \
  --member=serviceAccount:veritas-backend@docrack-veritas.iam.gserviceaccount.com \
  --role=roles/aiplatform.user
gcloud iam service-accounts keys create sa.json \
  --iam-account=veritas-backend@docrack-veritas.iam.gserviceaccount.com
```
Billing must be enabled. Store `sa.json` outside the repo; compose mounts it read-only at `/secrets/sa.json`; `GOOGLE_APPLICATION_CREDENTIALS=/secrets/sa.json`.

### Backend
- `services/ai/client.py`: `genai.Client(vertexai=True, project=settings.GCP_PROJECT, location=settings.GCP_LOCATION)` (google-genai SDK). Location `global` for Gemini; `GCP_EMBED_LOCATION` (default `us-central1`) for embeddings.
- Models (settings-driven): `gemini-2.5-pro` for PDF/audit; `gemini-2.5-flash` where `gemini-2.0-flash-exp` was (delete if truly dead); embeddings **`gemini-embedding-001` with `output_dimensionality=768`** — **re-normalize after truncation**.
- Structured output: `response_mime_type="application/json"` + `response_schema` (pydantic) on every JSON call — deletes all brace-parsing recovery code including the P1 stub. Generous `max_output_tokens`; pydantic validation failure = one retry.
- Retries: tenacity on 429/503/deadline, exponential backoff 2 s → 60 s, max 5 attempts, worker-side only.
- **Delete the garbage-vector fallback** (`np.random.rand(768)` on embed failure silently poisons retrieval): embed failure after retries **fails the job**.
- Alembic `0004_embeddings`: `embeddings(id BIGSERIAL, session_id FK CASCADE, sheet, chunk_text, metadata JSONB, embedding vector(768))`, index on `session_id`, no ANN index (per-session exact scan matches current FAISS IndexFlatIP behavior). Store normalized vectors; query `ORDER BY embedding <=> :q LIMIT k` filtered `WHERE session_id = :sid`.
- **Kill the singleton**: module-level `EnhancedGeminiService` with mutable index/context state → stateless per-job `AuditService(session_id)`; all retrieval via pgvector. Remove `faiss-cpu`, `google-generativeai`, `GOOGLE_API_KEY`, all `faiss_db/` handling.
- Fuzzy matching cap: pre-filter candidates (numeric/length band), cap ~20k cells per query, log truncation.

### Verify
Credentialed integration test: embed → 768-dim normalized, pgvector nearest-neighbor sane. Full audit on Vertex. **Cross-user isolation test**: two users upload different Excels simultaneously; each audit retrieves only its own session's chunks. Forced schema violation → clean retry/fail (no AttributeError). Image contains `google-genai`, not `google-generativeai`.

---

## Phase 6 — Session history + retention + frontend correctness fixes

### Backend
- `routers/sessions.py`: `GET /api/sessions` (last 10 for current user: id, kind, status, created_at, filenames, findings_count), `GET /api/sessions/{id}`, `DELETE /api/sessions/{id}`.
- `services/retention.py`: triggered synchronously after new-session commit (sessions only exceed 10 at creation — no cron needed): sessions beyond the newest 10 per user → `shutil.rmtree(UPLOAD_DIR/{sid})` then delete the row (CASCADE removes documents/embeddings/jobs). Files first, DB second; partial file-delete failures logged, not fatal. Skip sessions with a `running` job (picked up next round).

### Frontend
- `/history` page: session table (kind badge, filenames, status, date, findings, open/delete); "Open" routes to `/validation/:id` or `/audit/:id` by kind; History added to the Header nav.
- Fix `AuditDashboard.jsx`: it currently reads results ONLY from `location.state`, so refresh/deep-link = infinite spinner. Fetch `getAuditResults(id)` when state is absent; proper error state. Same pattern in `InteractiveValidation`. (This is what makes history-reopen possible.)
- Fix `Preview.jsx` parsers: `parseMultipleSheets` splits on `/$^/` (never matches) and `parseMultipleCells` splits on `!` (breaks `Sheet1!B5`). Parse with `/^(?:'([^']+)'|([^!]+))!([A-Z]+\d+)$/` per ref. Introduce **vitest** with unit tests for both.

### Verify
12 sessions → list returns 10, oldest 2 fully gone (rows, dirs, embeddings, jobs — verify by SQL count); other user untouched; refresh `/audit/:id` reloads from API; an old session opens from history; `Sheet1!B5` highlights correctly.

---

## Phase 7 — Excel viewer rewrite: server tiles + true on-demand loading

### Server
- **Fixed tile size 100×50** (the client never chooses dimensions — closes the unbounded-range hole).
- Precompute during the processing job (the workbook is already parsed there): per-tile JSON at `UPLOAD_DIR/{session_id}/tiles/{sheet_index}/{tr}_{tc}.json` (`{values, merges}`) + `tiles/meta.json`. Empty tiles absent → cheap empty response. Eliminates workbook-reopen-per-request. Lazy per-document-locked fallback for untiled files.
- Endpoints (authed + ownership-checked, replacing the old ones): `GET /api/excel/{document_id}/meta`, `GET /api/excel/{document_id}/tile?sheet=0&tr=3&tc=1`.

### Client (`useExcelTiles.js` + `ExcelViewer.jsx` rewrite)
- Fetch from react-window `onItemsRendered`: tiles intersecting viewport + 1-tile buffer (replaces the broken preload loop that fetches exactly one tile, and the no-op `handleScroll`).
- In-flight dedup map; `AbortController` per tile, aborted when leaving the buffer region / unmount / sheet switch.
- LRU cache, max 60 tiles, keyed `${documentId}:${sheet}:${tr}:${tc}` (fixes the unbounded, not-keyed-by-file cache); O(1) cell lookup instead of a linear scan per cell.
- Jump-to-highlight via the public `scrollToItem({align:'center'})` API (removes the `_outerRef` private-API hack); skeleton for pending tiles.
- Virtualize headers: two scroll-synced `FixedSizeList`s replace the one-DOM-node-per-row/col header strips (currently 20k divs re-rendered per scroll).
- Merged cells spanning tiles: include the merge in every intersecting tile with its anchor value; dedupe by anchor on render. Keep the `highlightedCells` prop contract identical (P6 fixes still work).

### Verify
20k×200 sheet: initial paint < 1 s, bottom-right shows data, bounded DOM node count, deduped/aborting tile requests in the network tab; clicking an audit finding jumps + highlights with surrounding tiles loaded; unauthenticated tile request → 401, another user's document → 403/404.

---

## Phase 8 — UI redesign, UI kit, CLAUDE.md rewrite, final cleanup

### UI kit (`frontend/src/components/ui/`)
`Button`, `Card`, `Badge` (status colors), `Table`, `Input`, `Modal`, `Spinner`, `EmptyState`, `PageHeader`. Real theme tokens in `tailwind.config.js` (brand scale, semantic colors, fonts, radius/shadow). Delete dead CSS + duplicate `@tailwind` directives in `App.css`/`index.css` (keep one entry css).

### Per-screen
- **Header**: real nav (Upload / History / Admin role-gated), user menu (change password, logout), mobile menu; branding centralized in one constants file (replace hardcoded "Orbicle Labs"/"docrack.ai").
- **Login / ChangePassword / AdminUsers / History**: restyle on the kit.
- **EnhancedFileUpload**: card dropzones, real progress, status badges.
- **InteractiveValidation** (1083 lines): split its 4 inline components into files under `components/validation/`; restyle; layout polish. (Optional stretch: Excel→PDF reverse linking.)
- **AuditDashboard**: findings table on the kit, themed charts, stat cards.
- Toasts themed once, consistent copy.

### CLAUDE.md rewrite (< 80 lines, replaces the 38 KB `claude.md`; normalize filename to `CLAUDE.md`)
1. What this is (2 sentences). 2. Architecture map (compose services, backend/frontend layout). 3. Run it (compose, local dev, seed admin, tests). 4. Key invariants (AI calls only in worker jobs; embeddings per-session in pgvector — never global; tiles 100×50 precomputed; retention = 10 sessions/user; Alembic owns schema; no secrets in repo). 5. Conventions (router-per-domain, config via `core/config.py` only, pydantic schemas, UI kit for all surfaces). 6. Gotchas (Vertex quota, sa.json mounting, Windows dev notes).

### Final cleanup
Rewrite README to match reality (it currently documents Docker/scripts that don't exist); final dependency prune both sides; root `.env.example` final; add `"dev": "vite"` + vitest scripts; confirm `venv`/`*.db` untracked.

### Verify
Visual pass on every route at 1440 px and 390 px; `npm run build` clean; grep zero stray branding strings; CLAUDE.md accurate against the final tree.

---

## Risk flags
1. **pgvector/FAISS parity**: side-by-side ranking sanity check on one real workbook before deleting FAISS.
2. **Vertex quotas** on a fresh project can throttle gemini-2.5-pro — tenacity + semaphore(2) mitigates; document the quota-increase path.
3. **gemini-embedding-001 truncated to 768 dims requires re-normalization** — silently degrades retrieval if forgotten.
4. Disk growth from previews/tiles is bounded only by retention — keep everything session-scoped so cleanup is one `rmtree`.
5. `--workers 2` forbids module-level mutable state — final review pass for stragglers.
6. Windows dev vs Linux containers: `pathlib` everywhere, named volumes for Postgres.

---

## Complete bug → phase assignment

Every issue found during the codebase audit, with the phase that fixes it. Nothing is left implicit — if a phase touches a file listed here, the fix is in that phase's scope.

| Issue | Phase |
|---|---|
| `SECRET_KEY` has an insecure hardcoded default | 1 (required env, no default) |
| Unauthenticated `/uploads` StaticFiles mount (any upload publicly downloadable) | 1 |
| `excel.py`: no auth, path traversal via `file_id`, hardcoded `backend/uploads` path, workbook reopened per request, no tile-size cap | 1 (auth/traversal/path/interim cap) → 7 (tiles/caching) |
| Uploads: no size limit, content-type-only validation, sync write blocking the event loop, CWD-relative dir | 1 (+ dir → Docker volume in 2) |
| `_json_recovery_strategies` / `_get_fallback_structure` called but don't exist (live AttributeError) | 1 (interim patch) → 5 (deleted via response_schema) |
| `excel_values` int-vs-list type confusion across main.py / enhanced_ai_service.py | 1 |
| `comprehensive_statistics["total_excel_values_extracted"]` divided but never incremented (always 0) | 1 (same normalization pass) |
| `get_db()` no rollback; `check_same_thread` passed unconditionally (breaks Postgres) | 1 → moot in 2 (Postgres-only) |
| Login handler logs attempted usernames at INFO/WARNING | 1 (logging setup: demote to debug, structured fields) |
| CORS hardcoded IPs; frontend hardcoded `localhost:8008`; dead vite proxy | 2 |
| No FKs, no Alembic, hand-rolled SQLite ALTER, DB file in repo, `venv/` tracked | 2 |
| Unsalted SHA-256 passwords; demo/admin/auditor hardcoded users; no rate limiting; 24 h non-revocable tokens; `role` column never enforced | 3 |
| `auth.js` swallows `error.status` → stale tokens never cleared; no 401 interceptor | 3 |
| Fire-and-forget `asyncio.create_task` jobs (orphaned on restart, GC-cancellable) | 4 (interim ref-set in 1) |
| Multi-MB result blobs on polling endpoints; full-PDF base64 preview rendered inline in a GET handler | 4 |
| Blocking `analyse_excel_comprehensive` on the event loop; `ProcessPoolExecutor` with no `max_workers` | 4 |
| `PdfAnalysisService` creates a new `ThreadPoolExecutor(4)` per instantiation and never shuts it down (leak) | 4 (worker handlers own one executor with proper shutdown) |
| Frontend polling loops (7 s / 10 s) with no timeout — spin forever on a dead job | 4 |
| Legacy `google-generativeai` SDK + raw API key; deprecated `gemini-2.0-flash-exp` object; legacy `embedding-001` | 5 |
| `np.random.rand(768)` garbage vectors on embed failure (silently poisons retrieval) | 5 |
| Global FAISS index overwritten per upload (cross-user leak/race); mutable `EnhancedGeminiService` singleton | 5 |
| Fuzzy matching unbounded O(pdf×cells) scan; tolerance comment says 1% but code uses 5% | 5 |
| Dead `__main__` blocks with `/Users/himanshusharma/...` paths in pdf_analysis.py etc. | 5 (deleted during the AI-layer rewrite) |
| `AuditDashboard` reads results only from `location.state` → refresh = infinite spinner (same in `InteractiveValidation`) | 6 |
| `Preview.jsx`: `parseMultipleSheets` splits on `/$^/` (never matches); `parseMultipleCells` splits on `!` breaking `Sheet1!B5` | 6 |
| `DiscrepancyList` sorts by `confidence_score` but renders `item.confidence` — confidence sort is a silent no-op | 6 (fixed with the dashboard data-flow work, one field name end-to-end) |
| Excel viewer: single-tile-only preload, no-op `handleScroll`, unvirtualized 20k-node headers, unbounded cache not keyed by file, `_outerRef` private-API hack, stale JSDoc | 7 |
| `Header.jsx` crashes if `user.username` undefined (`substring` on undefined) | 8 (Header rewrite; guard added) |
| `.xlsm` accepted by manual validation but rejected by dropzone accept map | 8 (upload screen rework — pick one behavior end-to-end) |
| `ErrorBoundary.componentDidCatch` empty (errors silently discarded); duplicate `<Toaster>`; dead state (`expandedSections`, `currentDataset`, unused helpers); broken/dead `healthCheck()` method | 8 (cleanup pass) |
| Dead CSS (`custom-scrollbar`, `animate-blob`), duplicate `@tailwind` directives, undefined `scrollbar-hide` class | 8 |
| Hardcoded branding ("Orbicle Labs", "docrack.ai"); README documents Docker/scripts that don't exist; 38 KB stale CLAUDE.md; unused deps both sides | 8 |

---

## Kickoff prompts (paste as-is to start each phase)

> **Phase 1:** Read plan.md Phase 1. Restructure backend/app into routers/core/db/services per the layout, add pydantic-settings config with required SECRET_KEY, replace the /uploads static mount with authenticated /api/files/{document_id}, secure and fix excel.py (auth, DB-based path resolution, UPLOAD_DIR, interim range cap), harden uploads (chunked write, size limit, magic bytes), apply the listed quick fixes, first requirements prune, add pytest smoke tests. No route paths or response shapes may change. Verify per plan.md Phase 1.

> **Phase 2:** Read plan.md Phase 2. Add docker-compose.yml (pgvector/pgvector:pg16, backend, frontend/nginx), multi-stage Dockerfiles, nginx.conf proxying /api, Alembic from scratch with 0001_baseline (users with is_active/must_change_password, unified audit_sessions, documents, vector extension), drop SQLite support, switch frontend api.js to relative /api with VITE_API_BASE_URL fallback and fix the vite dev proxy, root .env.example, untrack veritas.db and venv. Verify with a clean `docker compose up --build` full audit flow.

> **Phase 3:** Read plan.md Phase 3. Implement bcrypt hashing, 30-min access JWTs + rotating hashed refresh tokens (0002_auth), DB-backed login rate limiting/lockout, auth endpoints (login/refresh/logout/change-password), admin user-management endpoints with require_admin, env-seeded admin in the entrypoint, delete all hardcoded demo users. Frontend: fix auth.js status propagation, 401 refresh interceptor, forced change-password page, admin users page. Verify per plan.md Phase 3.

> **Phase 4:** Read plan.md Phase 4. Add the jobs table (0003_jobs) and worker container claiming via FOR UPDATE SKIP LOCKED with heartbeat + reaper, move process/audit background logic into worker handlers, convert start endpoints to 202+job insert, slim status endpoints to status/progress/error, move PDF preview rendering into the processing job writing PNGs served by GET /api/sessions/{id}/preview/{page}, add polling timeouts in the frontend. Verify restart-survival per plan.md Phase 4.

> **Phase 5:** Read plan.md Phase 5. GCP prerequisites are done (sa.json mounted, envs set). Migrate to google-genai with genai.Client(vertexai=True, project='docrack-veritas'), models gemini-2.5-pro/gemini-2.5-flash via settings, embeddings gemini-embedding-001 at output_dimensionality=768 with re-normalization, response_schema everywhere (delete brace-parsing), tenacity retries. Add the 0004_embeddings pgvector table, replace FAISS with per-session pgvector, replace the singleton with a per-job stateless service, delete the random-vector fallback (fail the job), cap fuzzy candidates at 20k. Remove google-generativeai and faiss-cpu. Verify cross-session isolation per plan.md Phase 5.

> **Phase 6:** Read plan.md Phase 6. Add routers/sessions.py (GET /api/sessions last-10, GET/DELETE /api/sessions/{id}) and services/retention.py triggered after session creation (rmtree session dir then cascading row delete; skip running jobs). Frontend: /history page wired into the Header nav; fix AuditDashboard and InteractiveValidation to fetch when location.state is missing; fix Preview.jsx parseMultipleSheets/parseMultipleCells with vitest unit tests. Verify the 12-session retention scenario per plan.md Phase 6.

> **Phase 7:** Read plan.md Phase 7. Rewrite the Excel viewer for on-demand tiles: server precomputes 100x50 tile JSON during processing (plus lazy fallback), authed GET /api/excel/{document_id}/meta and /tile endpoints; client fetches tiles intersecting viewport+1-tile buffer from onItemsRendered with in-flight dedup, AbortController cancellation, 60-tile LRU cache, O(1) cell lookup, public scrollToItem jump-to-cell, and virtualized scroll-synced headers. Handle cross-tile merges. Verify on a 20k-row sheet per plan.md Phase 7.

> **Phase 8:** Read plan.md Phase 8. Build the UI kit with tailwind theme tokens, restyle every screen per the per-screen table, split InteractiveValidation's inline components into files, centralize branding in one constants file, delete dead CSS. Rewrite CLAUDE.md per the outline (<80 lines), rewrite README to match reality, final dependency prune, add dev/test scripts. Verify visual pass + builds per plan.md Phase 8.

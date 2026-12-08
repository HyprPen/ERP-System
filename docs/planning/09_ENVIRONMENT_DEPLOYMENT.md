# 09 — Environment & Deployment Architecture

CampusCore supports two seamless execution modes using identical SQL migrations and application code:
1. **Local Non-Admin Development & CI Mode (Windows User-Space PostgreSQL 17.4 + Local Outbox/Storage)**
2. **Hosted / Docker Supabase Production Mode (Supabase PostgreSQL + GoTrue Auth + Supabase Storage + SMTP)**

---

## 1. Local Non-Admin PostgreSQL 17.4 Setup

Because the target Windows workstation operates under a non-admin user without Docker Desktop, `scripts/pg-local.ps1` provisions EnterpriseDB's portable PostgreSQL `17.4-1` binaries into user-space:
- **Binaries:** `%LOCALAPPDATA%\CampusCore\postgres\pgsql`
- **Cluster Data (UTF-8, `--locale=C`):** `%LOCALAPPDATA%\CampusCore\postgres\data`
- **Listener:** `127.0.0.1:54322` (matching `supabase/config.toml` `[db].port`)
- **Database:** `campuscore`
- **Roles:**
  - `postgres` (superuser — used **only** by `scripts/apply-migrations.ps1` and `scripts/db-reset.ps1`)
  - `campuscore_app` (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS LOGIN` — used by FastAPI & Pytest so PostgreSQL RLS is genuinely enforced)

---

## 2. Environment Variable Separation & Secret Hygiene

### Backend (`backend/.env`, gitignored; template in `backend/.env.example`)
| Variable | Local Default / Purpose |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://campuscore_app:campuscore_app_dev@127.0.0.1:54322/campuscore` |
| `MIGRATION_DATABASE_URL` | `postgresql+psycopg://postgres@127.0.0.1:54322/campuscore` |
| `AUTH_PROVIDER` | `local` (`supabase` for cloud GoTrue) |
| `JWT_SECRET` | Server-only HS256 signing secret (min 32 bytes) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` |
| `EMAIL_PROVIDER` | `local_outbox` (`smtp` for production) |
| `LOCAL_OUTBOX_DIR` | `.local_outbox` |
| `STORAGE_PROVIDER` | `local` (`supabase` for cloud Storage) |
| `LOCAL_STORAGE_DIR` | `.local_storage` |
| `STORAGE_SIGNING_SECRET` | Server-only HMAC-SHA256 secret for signed URLs |
| `SIGNED_URL_TTL_SECONDS` | `300` |
| `CORS_ORIGINS` | `["http://127.0.0.1:3000","http://localhost:3000"]` |
| `RATE_LIMIT_AUTH_PER_MIN` | `15` (set to `300` only when running multi-role Playwright E2E) |
| `RATE_LIMIT_HEAVY_PER_MIN` | `30` |
| `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY` | Optional — populated only in Supabase Cloud mode; **never** exposed to frontend |

### Frontend (`frontend/.env.local`, gitignored; template in `frontend/.env.example`)
| Variable | Value | Exposure |
|---|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | `/api/v1` | Client-safe same-origin path |
| `NEXT_PUBLIC_APP_NAME` | `CampusCore` | Client-safe display label |
| `BACKEND_INTERNAL_URL` | `http://127.0.0.1:8000` | Server-only Next.js rewrite target (rewritten to `${BACKEND_INTERNAL_URL}/api/v1/:path*`) |

**Security Rule:** `SUPABASE_SERVICE_ROLE_KEY`, `JWT_SECRET`, `STORAGE_SIGNING_SECRET`, and database credentials must **never** appear in `NEXT_PUBLIC_*` or anywhere in `frontend/src/**`.

---

## 3. Supabase Cloud / Production Deployment Flow

1. Provision a Supabase project (`PG 17`) and push migrations via `npx supabase db push`.
2. Configure private storage buckets (`reports`, `imports`, `avatars`) matching `supabase/config.toml`.
3. Deploy FastAPI behind HTTPS (Uvicorn + Gunicorn workers) with `AUTH_PROVIDER=supabase` (or `local`), `STORAGE_PROVIDER=supabase`, `EMAIL_PROVIDER=smtp`, and strict `CORS_ORIGINS`.
4. Deploy Next.js with `BACKEND_INTERNAL_URL` pointing to the private/internal FastAPI origin (without the `/api/v1` suffix) so `/api/v1/*` remains same-origin for browser `httpOnly` cookies.

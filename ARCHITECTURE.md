# System Architecture — CampusCore

## 1. Modular Monolith Design
CampusCore separates presentation, API orchestration/business logic, and persistence cleanly while keeping deployment simple:
- **Frontend (`frontend/`):** Next.js App Router (React, TypeScript, Tailwind CSS, shadcn/ui, Lucide, Recharts, TanStack Table, React Hook Form, Zod). Runs as the UI presentation tier and proxies `/api/v1/:path*` to FastAPI via `next.config.ts` rewrites.
- **Backend (`backend/`):** Python 3.13 + FastAPI modular monolith (`SQLAlchemy 2.x`, `psycopg[binary]` v3, `Pydantic v2`, `ReportLab`, `Pandas`, `OpenPyXL`, `Pytest`). Houses all domain services, `Decimal` result engine, ranking engine, PDF generation, async job worker, rate limiting, and audit logging.
- **Database & Infrastructure (`supabase/` + `scripts/`):** PostgreSQL 17.4 managed exclusively through 9 numbered Supabase CLI SQL migrations (`supabase/migrations/*.sql`) and `supabase/seed.sql`. Runs identically on Windows non-admin user-space PostgreSQL (`scripts/pg-local.ps1` on `127.0.0.1:54322`) and Docker/Cloud Supabase.

---

## 2. Authentication, Session & Same-Origin Proxy Flow

```text
Browser (127.0.0.1:3000)
  │  POST /api/v1/auth/login (same-origin)
  ▼
Next.js Rewrite (/api/v1/:path* -> ${BACKEND_INTERNAL_URL}/api/v1/:path*)
  │
  ▼
FastAPI Auth Service (AUTH_PROVIDER=local | supabase)
  ├── Verifies credentials against auth.users / GoTrue
  ├── Loads active profile + user_roles + permissions
  ├── Signs HS256 JWT (sub, email, role='authenticated', aud='authenticated')
  ├── Stores refresh token SHA-256 hash in public.auth_tokens
  └── Sets httpOnly, SameSite=Lax cookies (cc_access_token, cc_refresh_token)
```

- **Local Email Outbox (`EMAIL_PROVIDER=local_outbox`):** Email verification and password reset write structured JSON files into `backend/.local_outbox/` rather than leaking tokens in HTTP responses.
- **CSRF Defense:** Cookie-authenticated state-changing requests (`POST`, `PUT`, `PATCH`, `DELETE`) without a `Bearer` token must present an `Origin` or `Referer` matching `CORS_ORIGINS`.

---

## 3. Database Connection Pooling & PostgreSQL RLS Flow

1. FastAPI connects to PostgreSQL as **`campuscore_app`** (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS LOGIN`), **never** as `postgres`.
2. SQLAlchemy pool listeners (`checkout` / `checkin` / `reset`) execute `RESET ROLE; RESET request.jwt.claims; RESET app.allow_published_revision;` so connection state never leaks across requests.
3. For every authenticated request transaction:
   ```sql
   SET LOCAL ROLE authenticated;
   SELECT set_config('request.jwt.claims', :claims_json, true);
   ```
4. PostgreSQL RLS (`FORCE ROW LEVEL SECURITY` on all 40 tables) invokes `auth.uid()` and `SECURITY DEFINER` helpers (`current_user_has_role`, `current_user_has_permission`, `current_user_hod_department_ids`, `current_user_faculty_id`, `current_user_student_id`, `current_user_guardian_student_ids`) to enforce row-level isolation directly in the database engine.
5. Internal auth/background/audit transitions explicitly use `SET LOCAL ROLE service_role;` within tight transaction boundaries where `service_role_all` policies apply.

---

## 4. Storage, Signed URLs & Async Job Architecture

- **Private Buckets:** `reports`, `imports`, `avatars` — never exposed as public static routes.
- **Local Storage (`STORAGE_PROVIDER=local`):** Persists files under `backend/.local_storage/<bucket>/<uuid_key>` and serves them strictly via HMAC-SHA256 signed URLs (`/api/v1/storage/signed?token=...`, `SIGNED_URL_TTL_SECONDS=300`) after validating signature, expiry, and ownership/permission.
- **Supabase Storage (`STORAGE_PROVIDER=supabase`):** Delegates bucket uploads and signed URL generation to Supabase Storage API using server-only `SUPABASE_SERVICE_ROLE_KEY`.
- **Async Jobs (`public.async_jobs`):** ReportLab PDF generation, bulk CSV/XLSX exports, and optional bulk calculations persist a job record (`PENDING -> RUNNING -> COMPLETED | FAILED`) executed by FastAPI `BackgroundTasks`.

---

## 5. ERP Modular Extension Architecture
Future ERP modules register in `backend/app/core/module_registry.py` (`PLANNED_ERP_MODULES` with `status="PLANNED_EXTENSION"`, paired with typed service contracts and stubs in `backend/app/erp_stubs/interfaces.py` and `backend/app/erp_stubs/router.py`) implementing a shared `ErpModuleDescriptor` contract and expose capability status via `GET /api/v1/admin/modules`. Each future module attaches to existing core entities (`institutions`, `departments`, `academic_years`, `semesters`, `students`, `faculty`, `course_offerings`, `exams`, `notifications`) without altering examination tables.

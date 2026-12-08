# 06 — API Endpoint Specification (`/api/v1`)

All backend REST endpoints are served by FastAPI under the `/api/v1` prefix and proxied same-origin by Next.js (`next.config.ts` rewrites `/api/v1/:path*` -> `${BACKEND_INTERNAL_URL}/api/v1/:path*`, where `BACKEND_INTERNAL_URL` defaults to `http://127.0.0.1:8000` without the `/api/v1` suffix).

---

## 1. Envelope, Pagination & Error Contract

- **Single Resource Success:** `{ "data": { ... } }`
- **Paginated Collection Success:**
  ```json
  {
    "data": [ ... ],
    "meta": { "page": 1, "page_size": 20, "total": 100, "total_pages": 5 }
  }
  ```
- **Standard Error Envelope:**
  ```json
  {
    "error": {
      "code": "VALIDATION_ERROR",
      "message": "Human-readable explanation",
      "details": [ ... ]
    },
    "request_id": "uuid"
  }
  ```
- **Auth Transport:** `httpOnly; SameSite=Lax; Path=/` cookies (`cc_access_token`, `cc_refresh_token`) for browser sessions, or `Authorization: Bearer <jwt>` for API/Pytest clients. Cookie-authenticated state-changing requests enforce `Origin`/`Referer` validation against `CORS_ORIGINS`.
- **Rate Limits:** Auth endpoints (`RATE_LIMIT_AUTH_PER_MIN`, default `15/min`, `300/min` in E2E dev config) and heavy compute/import/report endpoints (`RATE_LIMIT_HEAVY_PER_MIN`, default `30/min`) return HTTP `429` + `Retry-After`.

---

## 2. Endpoint Inventory by Module

### 2.1 Health, Dashboard & Global Search
- `GET /api/v1/health` — DB connectivity & version check.
- `GET /api/v1/dashboard/summary` — Role-scoped KPIs and Recharts time-series/distribution data.
- `GET /api/v1/search?q=...` — RLS/role-scoped search across students, courses, exams, and results.

### 2.2 Authentication & Profile (`/api/v1/auth/*`)
- `POST /api/v1/auth/login` — Email/password login; sets `httpOnly` cookies + returns user/session info.
- `POST /api/v1/auth/register` — Self-registration (strictly `Student` or unlinked `Guardian`; rejects privileged roles with `403`/`422`); writes verification email to `local_outbox` or SMTP.
- `POST /api/v1/auth/logout` — Clears cookies and revokes refresh token.
- `POST /api/v1/auth/refresh` — Rotates refresh token.
- `POST /api/v1/auth/forgot-password` — Enumeration-safe `200 OK`; writes reset token email to `local_outbox`/SMTP.
- `POST /api/v1/auth/reset-password` — Validates token hash + resets password.
- `POST /api/v1/auth/verify-email` — Confirms email verification token.
- `GET /api/v1/auth/me` — Current profile, active roles, permissions, and linked student/faculty IDs.
- `GET /api/v1/auth/profile` — Current user profile details.
- `PATCH /api/v1/auth/profile` — Update own safe fields (`full_name`, `phone`, `preferred_theme`).
- `POST /api/v1/auth/profile/avatar` & `GET /api/v1/auth/profile/avatar` — Upload/retrieve user avatar via private `avatars` bucket.
- `POST /api/v1/auth/password` — Change password with current-password check.

### 2.3 Administration, Audit, Notifications, Storage & ERP Registry
- `GET/POST/PATCH/DELETE /api/v1/admin/users`, `POST /api/v1/admin/users/{id}/roles`, `DELETE /api/v1/admin/users/{id}/roles/{user_role_id}`
- `GET /api/v1/admin/roles`, `GET /api/v1/admin/permissions`
- `GET /api/v1/admin/audit-logs` (filter by actor, action, resource, status, date range)
- `GET /api/v1/admin/modules` — Lists core examination modules + 9 planned ERP stub modules.
- `GET /api/v1/notifications`, `PATCH /api/v1/notifications/{id}/read`, `POST /api/v1/notifications/read-all`
- `GET /api/v1/storage/signed?token=...`, `POST /api/v1/storage/assets/{id}/signed-url`

### 2.4 Academic Structure (`/api/v1/academic/*`)
- Full CRUD + filtering/pagination for: `institutions`, `departments`, `programs`, `academic-years`, `semesters`, `batches`, `sections`, `courses`, `course-offerings`.

### 2.5 Students & Faculty (`/api/v1/students/*`, `/api/v1/faculty/*`)
- `GET/POST/PATCH /api/v1/students`, `POST /api/v1/students/{id}/archive`
- `GET/POST /api/v1/students/{id}/progression`, `GET /api/v1/students/{id}/history`
- `GET/POST/PATCH/DELETE /api/v1/students/{id}/guardians`
- `POST/GET /api/v1/students/{id}/photo`
- `POST /api/v1/students/import`, `GET /api/v1/students/export` (CSV/XLSX)
- `GET/POST/PATCH /api/v1/faculty`, `POST /api/v1/faculty/{id}/archive`, `GET/POST /api/v1/faculty/{id}/assignments`
- `POST /api/v1/faculty/import`, `GET /api/v1/faculty/export`

### 2.6 Examinations & Marks (`/api/v1/exams/*`, `/api/v1/marks/*`)
- `GET/POST/PATCH /api/v1/exams`, `GET/POST/PATCH/DELETE /api/v1/exams/{id}/components`
- `GET/POST/PATCH /api/v1/exams/{id}/registrations`, `GET/POST /api/v1/exams/{id}/eligibility`
- `GET/PUT /api/v1/marks/grid` — Manual component-wise marks entry (`DRAFT`).
- `POST /api/v1/marks/import/upload` -> `POST /api/v1/marks/import/{batch_id}/stage` -> `GET /api/v1/marks/import/{batch_id}/preview` -> `POST /api/v1/marks/import/{batch_id}/commit` (atomic all-or-nothing commit; rejects `422` if `error_rows > 0`).
- `POST /api/v1/marks/submit`, `POST /api/v1/marks/verify`, `POST /api/v1/marks/lock`, `POST /api/v1/marks/correct` (requires `reason >= 10 chars`).
- `GET /api/v1/marks/history` — Immutable `marks_change_history` (never accessible to Student/Guardian).

### 2.7 Grading Schemes, Results, Revaluations, Rankings & Reports
- `GET/POST/PATCH /api/v1/grade-schemes`, `PUT /api/v1/grade-schemes/{id}/bands` (validates gapless `[0.00, 100.00]`).
- `POST /api/v1/results/preview` (non-mutating simulation), `POST /api/v1/results/calculate`
- `POST /api/v1/results/lifecycle/{transition}` (`submit`, `verify`, `approve`, `publish`, `archive`)
- `GET/POST/PATCH /api/v1/results/publications`, `POST /api/v1/results/publications/process-scheduled`
- `GET /api/v1/results/student/{student_id}`, `GET /api/v1/results/{id}`
- `POST /api/v1/results/{id}/revise`, `GET /api/v1/results/{id}/revisions`
- `GET/POST /api/v1/revaluations`, `POST /api/v1/revaluations/{id}/review`, `/approve`, `/reject`, `/apply`
- `POST /api/v1/rankings/compute`, `GET /api/v1/rankings/runs`, `GET /api/v1/rankings/runs/{id}`, `GET /api/v1/rankings/toppers`
- `POST /api/v1/reports/generate`, `POST /api/v1/reports/export-csv`, `POST /api/v1/reports/export-xlsx`, `GET /api/v1/reports/jobs`, `GET /api/v1/reports/jobs/{job_id}`, `GET /api/v1/reports/history`

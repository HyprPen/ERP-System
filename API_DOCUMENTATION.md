# API Documentation — CampusCore (`/api/v1`)

All endpoints are served under `/api/v1` by Python FastAPI (`http://127.0.0.1:8000`) and proxied same-origin by Next.js (`http://127.0.0.1:3000/api/v1/*`).

---

## 1. Authentication, Envelopes & Security Controls

### Authentication
- **Cookies (Browser):** `cc_access_token`, `cc_refresh_token` (`httpOnly`, `SameSite=Lax`, `Path=/`).
- **Bearer Header (API / Pytest):** `Authorization: Bearer <access_jwt>`.
- **CSRF Origin Guard:** Cookie-authenticated `POST`/`PUT`/`PATCH`/`DELETE` requests require `Origin` or `Referer` matching `CORS_ORIGINS`.

### Standard Response Envelopes
- **Item:** `{ "data": { ... } }`
- **Collection:** `{ "data": [ ... ], "meta": { "page": 1, "page_size": 20, "total": 100, "total_pages": 5 } }`
- **Error:** `{ "error": { "code": "...", "message": "...", "details": [...] }, "request_id": "..." }`

### Rate Limiting
- Auth endpoints (`/auth/login`, `/auth/register`, `/auth/forgot-password`, `/auth/reset-password`): `RATE_LIMIT_AUTH_PER_MIN` (`15/min` default, `300/min` for E2E dev).
- Heavy endpoints (`/marks/import/*`, `/results/calculate`, `/reports/generate`): `RATE_LIMIT_HEAVY_PER_MIN` (`30/min`).
- Exceeding limits returns `429 Too Many Requests` with `Retry-After` header.

---

## 2. Endpoint Reference

### Health, Dashboard & Global Search
- `GET /api/v1/health` — Checks FastAPI & PostgreSQL readiness.
- `GET /api/v1/dashboard/summary` — Role-scoped KPIs and Recharts series.
- `GET /api/v1/search?q=...` — RLS-scoped search across students, courses, exams, results.

### Auth & User Profile (`/api/v1/auth`)
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/register` *(Student/Guardian only; rejects privileged role fields with `403`/`422`)*
- `POST /api/v1/auth/logout`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/forgot-password` *(always returns generic `200 OK`; writes to `local_outbox` in dev)*
- `POST /api/v1/auth/reset-password`
- `POST /api/v1/auth/verify-email`
- `GET /api/v1/auth/me`
- `GET /api/v1/auth/profile`
- `PATCH /api/v1/auth/profile`
- `POST /api/v1/auth/profile/avatar`, `GET /api/v1/auth/profile/avatar`
- `POST /api/v1/auth/password`

### Admin, Audit, Notifications, Storage & ERP Registry
- `GET/POST/PATCH/DELETE /api/v1/admin/users`
- `POST /api/v1/admin/users/{id}/roles`, `DELETE /api/v1/admin/users/{id}/roles/{user_role_id}`
- `GET /api/v1/admin/roles`, `GET /api/v1/admin/permissions`
- `GET /api/v1/admin/audit-logs`
- `GET /api/v1/admin/modules`, `GET /api/v1/erp/registry`
- `GET /api/v1/notifications`, `PATCH /api/v1/notifications/{id}/read`, `POST /api/v1/notifications/read-all`
- `GET /api/v1/storage/signed?token=...`, `POST /api/v1/storage/assets/{id}/signed-url`

### Academic Structure (`/api/v1/academic`)
- CRUD endpoints for `institutions`, `departments`, `programs`, `academic-years`, `semesters`, `batches`, `sections`, `courses`, `course-offerings`.

### Students & Faculty (`/api/v1/students`, `/api/v1/faculty`)
- `GET/POST/PATCH /api/v1/students`, `POST /api/v1/students/{id}/archive`
- `GET/POST /api/v1/students/{id}/progression`, `GET /api/v1/students/{id}/history`
- `GET/POST/PATCH/DELETE /api/v1/students/{id}/guardians`
- `POST/GET /api/v1/students/{id}/photo`
- `POST /api/v1/students/import`, `GET /api/v1/students/export`
- `GET/POST/PATCH /api/v1/faculty`, `POST /api/v1/faculty/{id}/archive`, `GET/POST /api/v1/faculty/{id}/assignments`
- `POST /api/v1/faculty/import`, `GET /api/v1/faculty/export`

### Examinations & Marks (`/api/v1/exams`, `/api/v1/marks`)
- `GET/POST/PATCH /api/v1/exams`, `GET/POST/PATCH/DELETE /api/v1/exams/{id}/components`
- `GET/POST/PATCH /api/v1/exams/{id}/registrations`, `GET/POST /api/v1/exams/{id}/eligibility`
- `GET/PUT /api/v1/marks/grid`
- `POST /api/v1/marks/import/upload`
- `POST /api/v1/marks/import/{batch_id}/stage`
- `GET /api/v1/marks/import/{batch_id}/preview`
- `POST /api/v1/marks/import/{batch_id}/commit` *(atomic; `422` if any error row exists)*
- `POST /api/v1/marks/submit`, `POST /api/v1/marks/verify`, `POST /api/v1/marks/lock`, `POST /api/v1/marks/correct`
- `GET /api/v1/marks/history`

### Grading, Results, Revaluations, Rankings & Reports
- `GET/POST/PATCH /api/v1/grade-schemes`, `PUT /api/v1/grade-schemes/{id}/bands`
- `POST /api/v1/results/preview`, `POST /api/v1/results/calculate`
- `POST /api/v1/results/lifecycle/{transition}` (`submit`, `verify`, `approve`, `publish`, `archive`)
- `GET/POST/PATCH /api/v1/results/publications`, `POST /api/v1/results/publications/process-scheduled`
- `GET /api/v1/results`, `GET /api/v1/results/student/{student_id}`, `GET /api/v1/results/{id}`
- `POST /api/v1/results/{id}/revise`, `GET /api/v1/results/{id}/revisions`
- `GET/POST /api/v1/revaluations`, `POST /api/v1/revaluations/{id}/review`, `/approve`, `/reject`, `/apply`
- `POST /api/v1/rankings/compute`, `GET /api/v1/rankings/runs`, `GET /api/v1/rankings/runs/{id}`, `GET /api/v1/rankings/toppers`
- `POST /api/v1/reports/generate`, `POST /api/v1/reports/export-csv`, `POST /api/v1/reports/export-xlsx`, `GET /api/v1/reports/jobs`, `GET /api/v1/reports/jobs/{job_id}`, `GET /api/v1/reports/history`

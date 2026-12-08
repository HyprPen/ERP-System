# 01 — Project Architecture: CampusCore Academic & Examination Management Suite

**Document Status:** Approved Stage-1 Deliverable  
**Architecture Pattern:** Modular Monolith (Next.js App Router + Python FastAPI + PostgreSQL/Supabase)

---

## 1. Architectural Vision & Design Principles

**CampusCore** is a production-oriented, database-driven **Examination Result Processing System** architected as a **modular monolith** so that all core academic, examination, marks, decimal result computation, ranking, PDF reporting, and audit capabilities run cohesively in a single deployable backend while remaining cleanly partitioned for expansion into a full institutional ERP.

### Core Principles
1. **Modular Monolith, Zero Unnecessary Microservices:** All domain modules (`auth`, `academic`, `students`, `faculty`, `exams`, `marks`, `results`, `ranking`, `reports`, `dashboard`, `notifications`, `audit`, `storage`, `erp_stubs`) live in a single FastAPI application sharing a single transactional PostgreSQL database.
2. **Python as Primary Business & Calculation Engine:** All marks validation, 2-step staging/atomic commits, decimal-exact SGPA/CGPA/grade-band evaluation, ranking/tie-breaking, PDF generation (ReportLab), CSV/Excel processing (Pandas/OpenPyXL), and lifecycle transitions execute strictly server-side in Python.
3. **Database-First Integrity & Dual-Layer Authorization:** Schema changes are managed exclusively through 14-digit timestamped Supabase CLI SQL migrations (`supabase/migrations/*.sql`). Authorization is enforced in **both** FastAPI RBAC dependencies and PostgreSQL Row Level Security (`FORCE ROW LEVEL SECURITY`) using a non-superuser, `NOBYPASSRLS` runtime role (`campuscore_app`).
4. **Dual-Mode Local & Supabase Cloud Compatibility:** Identical SQL migrations and seeds run cleanly on both Windows user-space PostgreSQL 17.4 (`127.0.0.1:54322`, managed via `scripts/pg-local.ps1`) and Docker/Cloud Supabase CLI stacks (`npx supabase`).
5. **Same-Origin Cookie Security:** Next.js proxies `/api/v1/:path*` server-side to FastAPI (`BACKEND_INTERNAL_URL`, default `http://127.0.0.1:8000`, rewritten to `${BACKEND_INTERNAL_URL}/api/v1/:path*`), keeping browser API calls same-origin so `httpOnly; SameSite=Lax` auth cookies work cleanly without exposing backend secrets to client bundles.

---

## 2. System Context & Layer Diagram

```text
+-----------------------------------------------------------------------------------+
|                        Browser / Client (Desktop-First SaaS UI)                   |
|   Next.js 15 App Router + React + TypeScript + Tailwind + shadcn/ui + Recharts    |
|   - Same-origin requests to /api/v1/* (no NEXT_PUBLIC_* backend secrets)          |
+-----------------------------------------+-----------------------------------------+
                                          | HTTPS / HTTP (Same-Origin Proxy)
                                          v
+-----------------------------------------------------------------------------------+
|                     Next.js Server Rewrite (/api/v1/:path*)                       |
|   Forwards to `${BACKEND_INTERNAL_URL}/api/v1/:path*` (http://127.0.0.1:8000)   |
+-----------------------------------------+-----------------------------------------+
                                          | REST JSON + httpOnly Cookie / Bearer JWT
                                          v
+-----------------------------------------------------------------------------------+
|                         Python FastAPI Modular Monolith                           |
|  Middleware: Security Headers | CORS | CSRF Origin Check | Rate Limiter | Audit   |
|  -------------------------------------------------------------------------------  |
|  [m3_router.py]                                [m4_router.py]                     |
|   - auth (JWT, local/Supabase, local_outbox)    - exams (configs, components)     |
|   - admin (users, roles, audit, modules)        - marks (grid, 2-step CSV/XLSX)   |
|   - academic (multi-session hierarchy)          - results (Decimal engine, lifecycle|
|   - students (directory, guardians, photos)     - ranking (merit lists, tie-break)|
|   - faculty (directory, offerings)              - reports (ReportLab PDF, jobs)   |
|   - notifications & storage (signed URLs)       - dashboard & global search       |
|  -------------------------------------------------------------------------------  |
|  [erp_stubs/] -> ModuleRegistry & interfaces for 9 future ERP modules             |
+-----------------------+-----------------------------------+-----------------------+
                        | SQLAlchemy 2.x + psycopg v3       | Storage / Email Adapters
                        | SET LOCAL ROLE authenticated;     |
                        | set_config('request.jwt.claims')  |
                        v                                   v
+---------------------------------------+     +-------------------------------------+
|   PostgreSQL 17.4 / Supabase DB       |     | Private Storage & Email Outbox      |
|   - 40 Normalized Tables              |     | - Local: backend/.local_storage/    |
|   - FORCE RLS on all 40 tables        |     |   & backend/.local_outbox/          |
|   - campuscore_app (NOBYPASSRLS)      |     | - Cloud: Supabase Storage & SMTP    |
|   - Immutability triggers             |     +-------------------------------------+
+---------------------------------------+
```

---

## 3. Core Subsystem Responsibilities

### 3.1 Presentation Layer (`frontend/`)
- **Framework:** Next.js App Router, React, TypeScript, Tailwind CSS, shadcn/ui, Lucide icons.
- **Data & Forms:** TanStack Table (paginated, filterable, sortable directories), Recharts (role-specific analytics), React Hook Form + Zod (client validation mirroring backend Pydantic rules).
- **Zero Mock Fallbacks:** Every screen binds directly to `/api/v1/*` endpoints with loading skeletons, error alerts, empty states, and permission-gated navigation.

### 3.2 API & Application Layer (`backend/app/`)
- **Core (`app/core/`):** Settings (`pydantic-settings`), SQLAlchemy 2.x engine with connection-pool `RESET ROLE; RESET request.jwt.claims; RESET app.allow_published_revision;` hygiene, JWT validation, permission dependencies, rate limiting (`429` + `Retry-After`), structured error envelope, and ERP module registry.
- **Auth & Email Provider (`app/auth/`):** Dual adapter supporting `AUTH_PROVIDER=local` (bcrypt/scrypt password verification + `auth_tokens` + HS256 JWTs compatible with Supabase `auth.uid()`/`auth.role()`) and `AUTH_PROVIDER=supabase` (GoTrue REST). `EMAIL_PROVIDER=local_outbox` writes deterministic JSON payloads to `backend/.local_outbox/` for dev/E2E verification without live SMTP.
- **Storage Provider (`app/storage/`):** Private bucket abstraction (`reports`, `imports`, `avatars`) using HMAC-SHA256 signed URLs (`/api/v1/storage/signed?token=...`) locally or Supabase Storage signed URLs in cloud mode.
- **Result Engine (`app/results/engine.py`):** Independently testable, pure-Python `Decimal` (`ROUND_HALF_UP`) evaluation against DB-configured `grade_schemes` and gapless `[0.00, 100.00]` `grade_bands`.
- **Ranking Service (`app/ranking/service.py`):** Separate service computing `OVERALL_SEMESTER`, `DEPARTMENT`, `PROGRAM_CLASS`, `SECTION`, `SUBJECT`, `BATCH`, `EXAM`, and `HISTORICAL` merit lists with `COMPETITION` (`1, 1, 3`), `DENSE` (`1, 1, 2`), and `SECONDARY_PERCENTAGE` tie-breaking.
- **Async Job & Reporting Engine (`app/reports/`):** FastAPI `BackgroundTasks` persisted via `public.async_jobs` (`PENDING -> RUNNING -> COMPLETED | FAILED`) generating 6 institutional ReportLab PDF templates plus CSV/Excel exports.

### 3.3 Data Layer (`supabase/`)
- **40 Domain Tables** across 6 cohesive functional domains (`A` Core Identity/RBAC, `B` Academic Structure, `C` Students/Faculty/Enrollments, `D` Exams & Marks, `E` Grading/Results/Revisions, `F` Revaluation/Ranking/Async Jobs/Audit/Notifications/Storage).
- **Immutability Triggers:** Prevent `DELETE` on `audit_logs`, `marks_change_history`, and `result_revisions`; block silent updates to `PUBLISHED` `results` unless `app.allow_published_revision = 'true'` is set inside the revision transaction.

---

## 4. Future Institutional ERP Expansion Pattern

CampusCore isolates future ERP capabilities behind `backend/app/erp_stubs/` (`ModuleRegistry` + typed service interfaces) and dedicated schema extension points (`institution_id`, `department_id`, `academic_year_id`, `semester_id`, `student_id`, `faculty_id`, `profile_id`):

| Future Module Key | Planned Scope | Integration Boundary |
|---|---|---|
| `attendance` | Session/course attendance & eligibility percentage feed | Feeds `exam_registrations.eligibility_min_attendance_pct` check |
| `admission` | Applicant intake, merit admission & student provisioning | Provisions `students` + `student_academic_history` |
| `fee` | Fee structures, invoices, receipts & exam clearance hold | Hooks into `exam_registrations.is_eligible` |
| `timetable` | Room scheduling, slot allocation & exam seating | References `course_offerings` and `exams` |
| `library` | Catalog, circulation & no-dues clearance | Hooks into graduation/transcript clearance |
| `learning_management` | Course materials, assignments & internal assessment sync | Can feed `INTERNAL_ASSESSMENT` marks staging |
| `student_communication` | Broadcasts, SMS/email campaigns | Reuses `notifications` and email provider |
| `faculty_administration` | Leave, workload & appraisal tracking | Extends `faculty` and `course_offerings` |
| `institutional_announcements` | Notice board & academic calendar alerts | Extends `notifications` and dashboard widgets |

All 9 modules register as `status="PLANNED_EXTENSION"` in `GET /api/v1/admin/modules` and **never** render fake or non-functional buttons in the examination UI.

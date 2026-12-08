# 02 — Application Folder Structure

**Workspace Root:** `d:\Shubham\Coding\Examination Result Processing System`

---

## 1. Repository Layout

```text
Examination Result Processing System/
├── README.md                              # Quickstart, local PG/Supabase setup, dev accounts
├── PROJECT_OVERVIEW.md                    # Vision, problem statement, personas, ERP roadmap
├── ARCHITECTURE.md                        # System architecture, security, RLS & storage flows
├── DATABASE_SCHEMA.md                     # 40-table ERD, dictionary, constraints, RLS summary
├── API_DOCUMENTATION.md                   # /api/v1 contract, auth, envelopes, rate limits
├── RBAC_MATRIX.md                         # 8-role permission matrix & scoping invariants
├── TESTING.md                             # Pytest, Playwright & RLS verification guide
├── IMPLEMENTATION_STATUS.md               # M1–M8 progress checklist (Completed/Pending/Blocked)
├── .gitignore                             # Ignores .venv, node_modules, .next, .local_*, .env*
│
├── docs/
│   └── planning/
│       ├── 01_PROJECT_ARCHITECTURE.md
│       ├── 02_FOLDER_STRUCTURE.md
│       ├── 03_DATABASE_ERD.md
│       ├── 04_POSTGRESQL_SCHEMA_PLAN.md
│       ├── 05_ROLE_PERMISSION_MATRIX.md
│       ├── 06_API_ENDPOINT_SPEC.md
│       ├── 07_UI_UX_PAGE_HIERARCHY.md
│       ├── 08_DEVELOPMENT_ROADMAP.md
│       ├── 09_ENVIRONMENT_DEPLOYMENT.md
│       └── 10_TESTING_STRATEGY.md
│
├── scripts/
│   ├── pg-local.ps1                       # Non-admin Windows PostgreSQL 17.4 manager (port 54322)
│   ├── apply-migrations.ps1               # Ordered SQL migration runner (ON_ERROR_STOP=1) + -Seed
│   ├── db-reset.ps1                       # Clean DB drop/create + migrations + seed + RLS checks
│   └── verify-all.ps1                     # End-to-end gate verification runner (M8)
│
├── supabase/
│   ├── config.toml                        # Supabase CLI v3 configuration (DB port 54322, PG 17)
│   ├── seed.sql                           # Idempotent synthetic development seed data
│   └── migrations/
│       ├── 20260101000001_supabase_compat_stubs.sql
│       ├── 20260101000002_core_rbac_profiles.sql
│       ├── 20260101000003_academic_structure.sql
│       ├── 20260101000004_students_faculty_enrollments.sql
│       ├── 20260101000005_exams_and_marks.sql
│       ├── 20260101000006_grading_results_revisions.sql
│       ├── 20260101000007_revaluation_ranking_audit_files.sql
│       ├── 20260101000008_indexes_and_constraints.sql
│       └── 20260101000009_rls_policies.sql
│
├── backend/
│   ├── .env.example                       # Server-only backend environment template
│   ├── pyproject.toml                     # Managed via `python -m uv` (Python 3.13+)
│   ├── .local_storage/                    # Gitignored private buckets (reports/, imports/, avatars/)
│   ├── .local_outbox/                     # Gitignored verification/reset email JSON payloads
│   ├── app/
│   │   ├── main.py                        # FastAPI factory, middleware, lifespan, router mounts
│   │   ├── m3_router.py                   # M3 aggregator: auth, admin, academic, students, faculty, etc.
│   │   ├── m4_router.py                   # M4 aggregator: exams, marks, results, ranking, reports, dashboard
│   │   ├── core/                          # config, database (RESET ROLE pool), security, rate_limit, exceptions
│   │   ├── auth/                          # auth workflows, provider adapter, users/roles admin
│   │   ├── academic/                      # institutions, depts, programs, years, semesters, batches, sections, courses
│   │   ├── students/                      # student CRUD, guardians, photo, progression, CSV/XLSX import/export
│   │   ├── faculty/                       # faculty CRUD, course assignments, CSV/XLSX import/export
│   │   ├── exams/                         # exams, components, weights, registrations, eligibility
│   │   ├── marks/                         # manual grid, 2-step CSV/XLSX upload+stage+preview+commit, lock, history
│   │   ├── results/                       # Decimal engine, grade schemes/bands, lifecycle, scheduled publish, revisions
│   │   ├── ranking/                       # separate merit/ranking service (8 scopes, tie-breaking)
│   │   ├── reports/                       # ReportLab PDFs (6 templates), CSV/XLSX exports, async_jobs
│   │   ├── dashboard/                     # role-specific dashboard summary + global /api/v1/search
│   │   ├── notifications/                 # notification center endpoints
│   │   ├── audit/                         # immutable audit_logs query & helper
│   │   ├── storage/                       # file_assets + HMAC signed URL / Supabase storage adapter
│   │   └── erp_stubs/                     # future ERP module registry & interface contracts
│   └── tests/                             # Pytest suite (unit, integration, RBAC, RLS, PDF, security)
│
└── frontend/
    ├── .env.example                       # NEXT_PUBLIC_API_BASE_URL=/api/v1 + BACKEND_INTERNAL_URL
    ├── package.json                       # Next.js, React, Tailwind, shadcn/ui, Recharts, TanStack Table, Zod
    ├── tsconfig.json
    ├── next.config.ts                     # Rewrites /api/v1/:path* -> BACKEND_INTERNAL_URL
    ├── tailwind.config.ts
    ├── playwright.config.ts
    ├── e2e/                               # Playwright end-to-end browser workflows
    └── src/
        ├── app/
        │   ├── layout.tsx                 # Root font (Inter/Geist), ThemeProvider, AuthProvider
        │   ├── globals.css
        │   ├── (auth)/                    # /login, /register, /forgot-password, /reset-password, /verify-email
        │   └── (dashboard)/
        │       ├── layout.tsx             # App shell: collapsible sidebar, top nav, global search, notifications
        │       ├── dashboard/
        │       ├── academic/
        │       ├── students/              # list + [id] profile/history/guardians
        │       ├── faculty/               # list + [id] profile/assignments
        │       ├── exams/                 # list + [id] components/registrations
        │       ├── marks/                 # manual grid + 2-step CSV/XLSX import wizard + lock/history
        │       ├── results/               # grade schemes, lifecycle, publications, student results, revaluations
        │       ├── rankings/              # merit lists & toppers
        │       ├── reports/               # PDF/CSV/XLSX generator + async job status + downloads
        │       ├── admin/users/           # user & role administration
        │       ├── admin/audit/           # audit log viewer
        │       ├── notifications/
        │       ├── profile/
        │       └── settings/
        ├── components/
        │   ├── ui/                        # shadcn/ui primitives
        │   ├── layout/                    # Sidebar, TopNav, GlobalSearch, NotificationBell, ThemeToggle
        │   ├── dashboard/
        │   ├── academic/
        │   ├── students/
        │   ├── faculty/
        │   ├── exams/
        │   ├── marks/
        │   ├── results/
        │   ├── rankings/
        │   └── reports/
        ├── lib/
        │   ├── api-client.ts              # Same-origin /api/v1 fetch wrapper
        │   ├── auth-context.tsx           # Session hydration, permissions, role guards
        │   ├── types.ts
        │   ├── validators.ts
        │   ├── formatters.ts
        │   └── m7/                        # M7 exams/marks/results/rankings/reports helpers & types
        └── hooks/
```

---

## 2. Disjoint Module Ownership Boundaries

To guarantee clean incremental delivery and conflict-free collaboration:
- **M1:** Root docs, `docs/planning/*`, `scripts/pg-local.ps1`, `scripts/apply-migrations.ps1`, `scripts/db-reset.ps1`, `supabase/config.toml`, `.gitignore`.
- **M2:** `supabase/migrations/*.sql` and `supabase/seed.sql`.
- **M3:** Backend core, auth, RBAC, storage, audit, notifications, academic, students, faculty, ERP stubs (`m3_router.py`).
- **M4:** Backend exams, marks, results, ranking, reports, dashboard/search (`m4_router.py`).
- **M5:** `backend/tests/*`.
- **M6:** Frontend foundation, auth pages, app shell, dashboards, academic, students, faculty, admin, notifications, profile, settings.
- **M7:** Frontend exams, marks, results, rankings, reports (`frontend/src/lib/m7/*` + module routes/components).
- **M8:** `frontend/playwright.config.ts`, `frontend/e2e/*`, `scripts/verify-all.ps1`, and final `IMPLEMENTATION_STATUS.md` synchronization.

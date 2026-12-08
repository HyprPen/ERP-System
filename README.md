# CampusCore: Academic & Examination Management Suite

**CampusCore** is a production-oriented, database-driven **Examination Result Processing System** built as a **modular monolith** using **Next.js (App Router, TypeScript, Tailwind CSS, shadcn/ui, Recharts, TanStack Table)**, **Python FastAPI (SQLAlchemy 2.x, psycopg v3, Pydantic v2, ReportLab, Pandas, OpenPyXL)**, and **PostgreSQL 17 / Supabase** (with real Row Level Security, private signed-URL storage, and deterministic decimal grading & ranking engines).

---

## Key Capabilities
- **Multi-Session Academic Structure:** Configurable institutions, departments, programs, academic years, semesters, batches, sections, courses, and course offerings.
- **Role-Based Access Control & PostgreSQL RLS:** 8 fine-grained roles enforced in both FastAPI dependencies and PostgreSQL `FORCE ROW LEVEL SECURITY` using a non-superuser, `NOBYPASSRLS` runtime role (`campuscore_app`).
- **Marks Management & 2-Step Bulk Import:** Manual grid + CSV/Excel upload -> column mapping -> staging validation -> preview -> atomic all-or-nothing commit, followed by `DRAFT -> SUBMITTED -> VERIFIED -> LOCKED` workflow and immutable change history.
- **Deterministic Decimal Result Engine:** Exact `Decimal` (`ROUND_HALF_UP`) evaluation against DB-configured gapless `[0.00, 100.00]` grading schemes/bands, component-wise passing rules, SGPA, attempt-deduplicated CGPA, and transactional `DRAFT -> SUBMITTED -> VERIFIED -> CALCULATED -> APPROVED -> PUBLISHED -> ARCHIVED` lifecycle with immutable post-publication revisions.
- **Ranking & ReportLab PDF Suite:** Separate merit ranking service (`COMPETITION 1,1,3`, `DENSE`, `SECONDARY_PERCENTAGE`) across 8 scopes, plus 6 institutional ReportLab PDF templates and CSV/Excel exports generated asynchronously via `async_jobs` and delivered via private signed URLs.
- **Future ERP Ready:** Clean modular boundaries in `backend/app/erp_stubs/` for attendance, admission, fee, timetable, library, LMS, student communication, faculty administration, and announcements.

---

## Prerequisites (Windows Non-Admin Compatible)
- **Python 3.13+** with `uv` (`python -m uv`)
- **Node.js 24+** & **npm 11+**
- **PowerShell 5.1+** (no Administrator privileges or Docker Desktop required)
- **Supabase CLI** (`npx --yes supabase --version`, optional for cloud pushes)

---

## Quickstart (Local PostgreSQL 17.4 Mode)

### 1. Provision & Reset Local PostgreSQL 17.4 (`127.0.0.1:54322`)
```powershell
# Boot local user-space PostgreSQL 17.4, create database `campuscore` & role `campuscore_app`
powershell -ExecutionPolicy Bypass -File .\scripts\pg-local.ps1 ensure

# Reset database, apply all supabase/migrations/*.sql + supabase/seed.sql, and verify RLS
powershell -ExecutionPolicy Bypass -File .\scripts\db-reset.ps1
```

Other database helper commands:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\pg-local.ps1 status
powershell -ExecutionPolicy Bypass -File .\scripts\pg-local.ps1 stop
powershell -ExecutionPolicy Bypass -File .\scripts\pg-local.ps1 psql
powershell -ExecutionPolicy Bypass -File .\scripts\apply-migrations.ps1 -Seed
```

### 2. Backend Setup (FastAPI + Python `uv`)
```powershell
cd backend
Copy-Item .env.example .env
python -m uv sync
python -m uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 3. Frontend Setup (Next.js App Router)
```powershell
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```
Open `http://127.0.0.1:3000`. Next.js proxies `/api/v1/*` same-origin to FastAPI (`http://127.0.0.1:8000/api/v1/*`).

### 4. End-to-End Verification
```powershell
# Runs DB reset + 9 migrations/40 tables + Pytest + frontend lint/build + secret-hygiene check
powershell -ExecutionPolicy Bypass -File .\scripts\verify-all.ps1

# Also run Playwright E2E suite (requires backend + frontend dev/prod servers running)
powershell -ExecutionPolicy Bypass -File .\scripts\verify-all.ps1 -WithE2E
```

---

## Seeded Development Accounts (Password: `CampusCore#2026`)

| Email | Role | Scope |
|---|---|---|
| `superadmin@campuscore.edu` | `Super Administrator` | Global |
| `admin@campuscore.edu` | `College Administrator` | Institution (`CCIT`) |
| `controller@campuscore.edu` | `Examination Controller` | Institution (`CCIT`) |
| `hod.cse@campuscore.edu` | `Department HOD` | `CSE` Department |
| `faculty.cse@campuscore.edu` | `Faculty` | Assigned CSE Offerings |
| `student1@campuscore.edu` | `Student` | CSE Student 1 (also `student2`, `student3`, `student4.ece`) |
| `guardian1@campuscore.edu` | `Guardian` | Verified link to `student1` only |
| `auditor@campuscore.edu` | `Auditor` | Institution Read-Only |

---

## Documentation Index
- [Project Overview](PROJECT_OVERVIEW.md)
- [Architecture](ARCHITECTURE.md)
- [Database Schema](DATABASE_SCHEMA.md)
- [API Documentation](API_DOCUMENTATION.md)
- [RBAC Matrix](RBAC_MATRIX.md)
- [Testing Guide](TESTING.md)
- [Implementation Status](IMPLEMENTATION_STATUS.md)
- Planning Deliverables: [`docs/planning/`](docs/planning/)

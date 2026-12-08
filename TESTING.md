# Testing Guide — CampusCore

## 1. Seeded Synthetic Test Accounts
All synthetic accounts share the development password: **`CampusCore#2026`**

| Email | Role | Purpose in Tests |
|---|---|---|
| `superadmin@campuscore.edu` | `Super Administrator` | Global admin, role assignment, audit tests |
| `admin@campuscore.edu` | `College Administrator` | Academic/student/faculty setup, superadmin escalation block test |
| `controller@campuscore.edu` | `Examination Controller` | Exam setup, marks lock/correct, calculation, approval, publication, revisions |
| `hod.cse@campuscore.edu` | `Department HOD` | CSE department scoping, `SUBMITTED -> VERIFIED` transition, ECE isolation test |
| `faculty.cse@campuscore.edu` | `Faculty` | Assigned CSE offerings marks entry/import/submit, unassigned offering isolation test |
| `student1@campuscore.edu` | `Student` | CSE Sem 3 student (plus `student2`, `student3`, `student4.ece` for ranking/ties/isolation) |
| `guardian1@campuscore.edu` | `Guardian` | Verified link to `student1` only; blocked from `student2`/`student4.ece` |
| `auditor@campuscore.edu` | `Auditor` | Read-only audit inspection; blocked from all mutations |

---

## 2. Verification Commands

### 2.1 Local Database Reset & RLS Verification
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\db-reset.ps1
```
Confirms all 9 SQL migrations (`20260101000001`..`009`) + `supabase/seed.sql` apply cleanly, all 40 tables have `FORCE ROW LEVEL SECURITY`, and `campuscore_app` has `rolsuper=f` and `rolbypassrls=f`.

### 2.2 Backend Pytest Suite
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
# or via uv:
python -m uv run pytest -v
```
Validates 6 test modules (`test_auth_rbac_security.py`, `test_rls_and_scoping.py`, `test_academic_students_faculty.py`, `test_marks_staging_workflow.py`, `test_result_engine_lifecycle.py`, `test_ranking_and_reports.py`) covering auth & `local_outbox`, self-registration escalation rejection, 8-role RBAC, direct PostgreSQL RLS enforcement, IDOR protection, 2-step marks staging/atomic commit rollback, `Decimal` result engine & gapless grade bands, SGPA/CGPA attempt deduplication, competition tie-breaking (`1, 1, 3`), transactional lifecycle & scheduled publication, immutable post-publication revisions, ReportLab PDF `async_jobs`, and rate limiting (`429`).

### 2.3 Frontend Lint & Production Build
```powershell
cd frontend
npm run lint
npm run build
```

### 2.4 Playwright Browser E2E Suite
With local PostgreSQL (`54322`), FastAPI (`8000`, `RATE_LIMIT_AUTH_PER_MIN=300` for multi-role test sessions), and Next.js (`3000`) running:
```powershell
cd frontend
npx playwright test
```
Covers 5 E2E specs (`auth_and_roles.spec.ts`, `academic_students_faculty.spec.ts`, `exams_and_marks.spec.ts`, `results_rankings_reports.spec.ts`, `student_guardian_isolation.spec.ts`).

### 2.5 Security & Secret Exposure Check
Verify that `SERVICE_ROLE`, `JWT_SECRET`, `POSTGRES_PASSWORD`, and `DATABASE_URL` never appear in `frontend/.env*` or `frontend/src/**`.

### 2.6 Single-Command Verification (`scripts/verify-all.ps1`)
```powershell
# Runs db-reset.ps1 + backend Pytest + frontend lint/build + frontend secret-hygiene check
powershell -ExecutionPolicy Bypass -File .\scripts\verify-all.ps1

# Include Playwright E2E suite (requires backend + frontend servers running)
powershell -ExecutionPolicy Bypass -File .\scripts\verify-all.ps1 -WithE2E
```

# 10 — Testing & Verification Strategy

CampusCore validates correctness and security across **4 verification layers**: Database/RLS, Backend Pytest Suite, Frontend Static Build/Lint, and Playwright Browser E2E.

---

## 1. Layer 1: Database Migration, Constraint & RLS Verification

- **Tooling:** `powershell -ExecutionPolicy Bypass -File .\scripts\db-reset.ps1`
- **Verifies:**
  - All 9 SQL migrations (`20260101000001`..`009`) execute cleanly with `ON_ERROR_STOP=1`.
  - Synthetic seed data (`supabase/seed.sql`) populates all 40 tables idempotently.
  - `FORCE ROW LEVEL SECURITY` is enabled on all 40 domain tables.
  - `campuscore_app` has `rolsuper = false` and `rolbypassrls = false`.

---

## 2. Layer 2: Backend Pytest Suite (`backend/tests/`)

Executed via `python -m uv run pytest -v` against the live local PostgreSQL 17.4 database using `campuscore_app`:

| Test Domain | Positive & Negative Scenarios Verified |
|---|---|
| **Auth & Outbox** | Login, cookie flags (`httpOnly`, `SameSite=Lax`), refresh rotation, email verification & password reset via `local_outbox`, enumeration-safe `/forgot-password`, self-registration privilege-escalation rejection (`403`/`422`), rate limit (`15/min -> 429`). |
| **RBAC & IDOR** | All 8 roles verified against allowed & forbidden endpoints; `College Administrator` blocked from assigning `Super Administrator`; `Auditor` blocked from all mutations. |
| **PostgreSQL RLS** | Direct DB session tests verifying `Student` sees only own published results and gets 0 rows on `marks`/`marks_change_history`; `Guardian` sees only verified linked students; `Faculty` restricted to assigned offerings and `DRAFT -> SUBMITTED` `WITH CHECK`; `Department HOD` restricted to own department and `SUBMITTED -> VERIFIED`. |
| **Marks Import** | 2-step CSV/XLSX upload -> stage -> preview -> atomic commit; invalid rows (duplicate, out-of-range, missing, non-numeric, locked target) reject commit (`422`) with zero partial writes to `marks`. |
| **Decimal Result Engine** | Exact `Decimal` (`ROUND_HALF_UP`) math, gapless `[0.00, 100.00]` band validation, raw vs weighted components, component-wise mandatory passing, `PASS`/`FAIL`/`ABSENT`/`WITHHELD`/`INCOMPLETE`/`MALPRACTICE` precedence, SGPA denominator including fails, CGPA latest-attempt deduplication. |
| **Ranking Service** | `COMPETITION` (`1, 1, 3`), `DENSE` (`1, 1, 2`), `SECONDARY_PERCENTAGE`, exclusion of unpublished/failed results from official lists, authorized-only preview rankings. |
| **Lifecycle & Revisions** | `DRAFT -> SUBMITTED -> VERIFIED -> CALCULATED -> APPROVED -> PUBLISHED -> ARCHIVED`, scheduled publication execution, trigger rejection of silent updates on published results, auditable `result_revisions` + `audit_logs`. |
| **ReportLab & Storage** | All 6 PDF templates generate valid `%PDF` bytes via `async_jobs`, CSV/XLSX exports succeed, HMAC signed URLs enforce TTL and ownership. |

---

## 3. Layer 3: Frontend Lint & Production Build

- Executed via `cd frontend; npm run lint; npm run build`
- Verifies TypeScript strictness, ESLint compliance, App Router compilation, and absence of any server-only secrets in `frontend/src/**`.

---

## 4. Layer 4: Playwright End-to-End Browser Suite (`frontend/e2e/`)

Executed via `cd frontend; npx playwright test` with live FastAPI (`127.0.0.1:8000`) + Next.js (`127.0.0.1:3000`) + PostgreSQL (`127.0.0.1:54322`):
1. Auth login/logout/profile/forgot-password flow via `local_outbox`.
2. Academic & Exam configuration + component weight validation.
3. Faculty manual marks grid + 2-step CSV/Excel bulk import with preview & atomic commit + submit.
4. HOD verification -> Controller calculation, approval & publication.
5. Student & Guardian published result viewing, revaluation submission, topper/merit list inspection, and ReportLab PDF/CSV/Excel download verification.
6. Zero console/page errors, zero HTTP 500s, and zero non-functional UI controls.

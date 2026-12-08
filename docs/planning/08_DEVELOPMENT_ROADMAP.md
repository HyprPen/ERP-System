# 08 — Incremental Development Roadmap (M1–M8)

CampusCore is delivered across **8 strictly scoped, disjoint-file milestones** where each milestone is verified by automated checks before advancing.

---

## Milestone Plan

| Milestone | Scope & Deliverables | Gate Verification |
|---|---|---|
| **M1: Planning, Docs & Local PG Tooling** | 10 planning deliverables (`docs/planning/*`), 8 root docs, `.gitignore`, `supabase/config.toml`, Windows non-admin PG 17.4 scripts (`pg-local.ps1`, `apply-migrations.ps1`, `db-reset.ps1`) | `pg-local.ps1 ensure` boots PG 17.4 on `127.0.0.1:54322`, creates `campuscore` & `campuscore_app` (`NOBYPASSRLS`) |
| **M2: Migrations, RLS & Seed** | 9 numbered 14-digit Supabase SQL migrations (`20260101000001`..`009`) covering 40 tables, immutability triggers, `FORCE ROW LEVEL SECURITY` + `service_role_all` + role policies, and idempotent `supabase/seed.sql` | `scripts/db-reset.ps1` passes cleanly with 40 public tables, 40 RLS-forced tables, and seeded test accounts/data |
| **M3: Backend Core, Auth, RBAC & Directories** | FastAPI app (`main.py`, `m3_router.py`), `RESET ROLE` SQLAlchemy pool hygiene, local/Supabase auth + `local_outbox`, HMAC signed local/Supabase storage, audit, notifications, academic CRUD, students (+guardians/photo/import/export), faculty, ERP stubs | App boots cleanly, `/api/v1/health` returns 200, auth + directory endpoints verified |
| **M4: Backend Exams, Marks, Results, Ranking & Reports** | `m4_router.py`, exams/components, 2-step marks staging/atomic commit/lock/history, `Decimal` result engine + gapless grade bands, lifecycle + scheduled publish + immutable revisions + revaluations, ranking service, ReportLab 6 PDF templates + `async_jobs` exports, role dashboard & search | Full calculation, ranking, lifecycle, PDF generation, and export workflows functional via `/api/v1` |
| **M5: Backend Pytest Suite** | Comprehensive Pytest unit, integration, RBAC, PostgreSQL RLS (`campuscore_app`), IDOR, rate-limit, Decimal math, tie-break, lifecycle, revision, and PDF tests | `python -m uv run pytest -v` passes 100% |
| **M6: Frontend Foundation, Auth & Admin/Directory UI** | Next.js App Router setup, `/api/v1` proxy rewrites, Tailwind/shadcn, theme toggle, permission-gated shell (with M6+M7 routes & global search), auth flows, role Recharts dashboards, academic/student/faculty/admin/notifications/profile/settings pages | `npm run lint` and `npm run build` pass |
| **M7: Frontend Exams, Marks, Results, Rankings & Reports UI** | Exams & component weights UI, manual marks grid & 2-step CSV/Excel mapping/preview/commit wizard, grade schemes, lifecycle console, published results & revisions, revaluations, rankings/toppers, reports & `async_jobs` polling | `npm run lint` and `npm run build` pass with all M7 screens wired to live APIs |
| **M8: Playwright E2E & Final Verification** | Playwright config, full browser E2E workflows across roles, `scripts/verify-all.ps1`, final security/env scan & `IMPLEMENTATION_STATUS.md` verification sync | `db-reset.ps1`, `pytest`, `npm run lint && npm run build`, and `npx playwright test` all pass |

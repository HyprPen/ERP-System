# 07 — UI/UX Page Hierarchy & Design System

CampusCore delivers a desktop-first, responsive SaaS workspace built with **Next.js App Router, React, TypeScript, Tailwind CSS, shadcn/ui, Lucide icons, Recharts, TanStack Table, React Hook Form, and Zod**. Every control maps directly to a live `/api/v1/*` workflow — zero decorative or non-functional UI elements and zero mock-data fallbacks.

---

## 1. Visual Design System & Shell Architecture

- **Typography:** `Inter` / `Geist` sans-serif with tabular numerals (`tabular-nums`) for marks, percentages, SGPA, CGPA, and rank positions.
- **Themes:** Light & Dark modes persisted via `ThemeProvider` + `PATCH /api/v1/auth/profile` (`preferred_theme`).
- **App Shell (`src/app/(dashboard)/layout.tsx`):**
  - **Collapsible Left Sidebar:** Permission-gated navigation links covering all modules (`/dashboard`, `/academic`, `/students`, `/faculty`, `/exams`, `/marks`, `/results`, `/rankings`, `/reports`, `/admin/users`, `/admin/audit`, `/notifications`).
  - **Top Navigation Bar:** Dynamic breadcrumbs, global search bar (`GET /api/v1/search`), notification bell with unread badge (`GET /api/v1/notifications`), theme toggle, and user profile menu (`/profile`, `/settings`, Logout).
  - **Consistent States:** Skeleton loaders during fetch, empty-state action prompts, inline Zod validation errors, and toast feedback for mutations.

---

## 2. Route & Page Hierarchy

### 2.1 Public Authentication Routes (`src/app/(auth)/`)
- `/login` — Email/password login + role-aware redirect to `/dashboard`.
- `/register` — Student self-registration (`account_type: "Student"`) with password strength & email verification trigger (Guardian, faculty, and administrative accounts are provisioned by institution administrators).
- `/forgot-password` — Enumeration-safe reset request screen.
- `/reset-password` — Token + new password submission screen.
- `/verify-email` — Email verification token confirmation screen.

### 2.2 Authenticated Dashboard & Operational Routes (`src/app/(dashboard)/`)
- `/dashboard` — Role-adaptive Recharts dashboard:
  - *Admin / Controller:* Institution KPIs, exam lifecycle funnel, pass/fail & grade distribution charts, pending revaluation/publication queues.
  - *HOD:* Department course pass rates, pending marks verifications, department toppers.
  - *Faculty:* Assigned course offerings, marks draft/submission completion chart.
  - *Student / Guardian:* Latest SGPA/CGPA cards, semester SGPA trend line chart, recent published results, notifications.
  - *Auditor:* Audit activity summary & compliance readouts.
- `/academic` — Tabbed management for Institutions, Departments, Programs, Academic Years, Semesters, Batches, Sections, Courses, and Course Offerings.
- `/students` & `/students/[id]` — Searchable/sortable TanStack Table directory, CSV/Excel import & export, create/edit/archive dialogs, student detail with photo upload, guardians tab, and academic progression history.
- `/faculty` & `/faculty/[id]` — Faculty directory, CSV/Excel import/export, create/edit/archive, course offering assignment view.
- `/exams` & `/exams/[id]` — Examination setup, weighted component builder (`INTERNAL_ASSESSMENT`, `MID_SEMESTER`, `END_SEMESTER`, `PRACTICAL`, `LABORATORY`, `VIVA`, `PROJECT`), student registration & eligibility management.
- `/marks` — Two focused workspaces:
  1. **Manual Marks Grid:** Component-wise score entry, absent toggles, save `DRAFT`, `Submit`, `Verify`, `Lock`, controlled `Correct` (with reason), and `marks_change_history` drawer.
  2. **2-Step Bulk CSV/Excel Import Wizard:** Upload -> Column Mapping -> Validation Preview table (highlighting `VALID` vs `ERROR` rows) -> Atomic Commit.
- `/results` — Grade schemes & gapless band editor, calculation simulation preview, transactional lifecycle console (`DRAFT -> SUBMITTED -> VERIFIED -> CALCULATED -> APPROVED -> PUBLISHED -> ARCHIVED`), scheduled release controls, student/guardian published marksheet view, post-publication revision dialog & revision timeline, and revaluation requests queue.
- `/rankings` — Scope selector (`OVERALL_SEMESTER`, `DEPARTMENT`, `PROGRAM_CLASS`, `SECTION`, `SUBJECT`, `BATCH`, `EXAM`, `HISTORICAL`), criteria & tie-break selector (`COMPETITION 1,1,3`, `DENSE`, `SECONDARY_PERCENTAGE`), preview vs official merit table, and topper cards.
- `/reports` — Report generator for all 6 ReportLab PDF templates + CSV/Excel exports, persistent `async_jobs` status poller, and signed URL download history.
- `/admin/users` — User provisioning, role assignment/revocation (with superadmin guard), and ERP module registry status panel.
- `/admin/audit` — Filterable immutable audit log explorer.
- `/notifications` — Full notification inbox with mark-read / mark-all-read.
- `/profile` & `/settings` — Profile details, avatar upload, password change, and theme preferences.

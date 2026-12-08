# 05 — Role & Permission Matrix (RBAC + PostgreSQL RLS)

CampusCore enforces fine-grained, permission-based authorization across **8 system roles** in **both** FastAPI route dependencies and PostgreSQL Row Level Security (`FORCE ROW LEVEL SECURITY` with `NOBYPASSRLS` runtime role `campuscore_app`).

---

## 1. The 8 System Roles & Scoping Rules

| # | Role Name | Slug | Data Scope | Primary Responsibilities |
|---|---|---|---|---|
| 1 | `Super Administrator` | `super_administrator` | Global | Full system administration, role assignment (`super_administrator` included), institutional configuration, audit review |
| 2 | `College Administrator` | `college_administrator` | Institution | Academic structure, student/faculty directories, exam & grade scheme setup (`exams.manage`), non-superadmin user management, reports, audit review |
| 3 | `Examination Controller` | `examination_controller` | Institution | Exam scheduling, component weights, marks verification/locking/correction, grade schemes (`exams.manage`), result calculation/approval/publication/revision/archival, rankings, revaluations, reports |
| 4 | `Department HOD` | `department_hod` | `user_roles.department_id` / `departments.hod_profile_id` | Department-scoped academic read, students/faculty (`create`/`update`/`export`), marks verification (`SUBMITTED -> VERIFIED`), result preview/verification, dept ranking preview, revaluation review, dept reports |
| 5 | `Faculty` | `faculty` | Assigned `course_offerings` / `exam_components` | View enrolled roster, enter/import/submit `DRAFT` marks for assigned subjects, view assigned subject result summaries & course mark reports |
| 6 | `Student` | `student` | Own `students.profile_id = auth.uid()` | View own profile, exam registrations, **published** results/transcripts, official toppers, submit revaluation requests on own published subjects, download own PDFs |
| 7 | `Guardian` | `guardian` | Verified linked `student_guardians` | View linked student profiles, **published** results, official toppers, download linked student marksheets, read own notifications |
| 8 | `Auditor` | `auditor` | Institution (Read-Only) | Read-only inspection of `audit_logs`, academic records, students, faculty, exams, marks, results, rankings, revaluations, and reports |

---

## 2. Granular Permission Matrix (`permissions.code` in `supabase/seed.sql`)

*Note: Grade scheme reads (`GET /api/v1/grade-schemes`) require `academic.read`; grade scheme & band mutations (`POST`/`PATCH`/`PUT`) require `exams.manage` (`backend/app/results/grade_schemes_router.py`).*

| Permission Code | Super Admin | College Admin | Exam Controller | Dept HOD | Faculty | Student | Guardian | Auditor |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| `users.read` | Yes | Yes | — | — | — | — | — | — |
| `users.manage` | Yes | Yes (non-SA) | — | — | — | — | — | — |
| `roles.assign` | Yes (all) | Yes (non-SA) | — | — | — | — | — | — |
| `audit.read` | Yes | Yes | — | — | — | — | — | Yes |
| `academic.read` | Yes | Yes | Yes | Yes (dept) | Yes | Yes | Yes | Yes |
| `academic.manage` | Yes | Yes | — | — | — | — | — | — |
| `students.read` | Yes | Yes | Yes | Yes (dept) | Yes (assigned) | Yes (self) | Yes (linked) | Yes |
| `students.create` | Yes | Yes | — | Yes (dept) | — | — | — | — |
| `students.update` | Yes | Yes | — | Yes (dept) | — | — | — | — |
| `students.archive` | Yes | Yes | — | — | — | — | — | — |
| `students.import` | Yes | Yes | — | — | — | — | — | — |
| `students.export` | Yes | Yes | — | Yes (dept) | — | — | — | — |
| `faculty.read` | Yes | Yes | Yes | Yes (dept) | Yes (self) | — | — | Yes |
| `faculty.create` | Yes | Yes | — | Yes (dept) | — | — | — | — |
| `faculty.update` | Yes | Yes | — | Yes (dept) | — | — | — | — |
| `faculty.archive` | Yes | Yes | — | — | — | — | — | — |
| `faculty.import` | Yes | Yes | — | — | — | — | — | — |
| `faculty.export` | Yes | Yes | — | Yes (dept) | — | — | — | — |
| `exams.read` | Yes | Yes | Yes | Yes (dept) | Yes (assigned) | Yes (self) | — | Yes |
| `exams.manage` | Yes | Yes | Yes | — | — | — | — | — |
| `marks.read` | Yes | Yes | Yes | Yes (dept) | Yes (assigned) | **NO** | **NO** | Yes |
| `marks.enter` | Yes | — | — | — | Yes (DRAFT, assigned) | — | — | — |
| `marks.import` | Yes | — | — | — | Yes (assigned) | — | — | — |
| `marks.submit` | Yes | — | — | — | Yes (assigned) | — | — | — |
| `marks.verify` | Yes | — | Yes | Yes (dept) | — | — | — | — |
| `marks.lock` | Yes | — | Yes | — | — | — | — | — |
| `marks.correct` | Yes | — | Yes | — | — | — | — | — |
| `results.read` | Yes | Yes | Yes | Yes (dept) | Yes (assigned) | Yes (pub self) | Yes (pub linked) | Yes |
| `results.preview` | Yes | — | Yes | Yes (dept) | — | — | — | — |
| `results.calculate` | Yes | — | Yes | — | — | — | — | — |
| `results.verify` | Yes | — | Yes | Yes (dept) | — | — | — | — |
| `results.approve` | Yes | — | Yes | — | — | — | — | — |
| `results.publish` | Yes | — | Yes | — | — | — | — | — |
| `results.revise` | Yes | — | Yes | — | — | — | — | — |
| `results.archive` | Yes | — | Yes | — | — | — | — | — |
| `rankings.read` | Yes | Yes | Yes | Yes (dept) | — | Yes (official) | Yes (official) | Yes |
| `rankings.preview` | Yes | — | Yes | Yes (dept) | — | — | — | — |
| `rankings.compute` | Yes | — | Yes | — | — | — | — | — |
| `revaluation.read` | Yes | Yes | Yes | Yes (dept) | — | Yes (own) | — | Yes |
| `revaluation.create` | Yes | — | — | — | — | Yes (own pub) | — | — |
| `revaluation.review` | Yes | — | Yes | Yes (dept) | — | — | — | — |
| `revaluation.approve` | Yes | — | Yes | — | — | — | — | — |
| `revaluation.apply` | Yes | — | Yes | — | — | — | — | — |
| `reports.generate` | Yes | Yes | Yes | Yes (dept) | Yes (assigned) | — | — | — |
| `reports.download` | Yes | Yes | Yes | Yes (dept) | Yes (assigned) | Yes (self) | Yes (linked) | Yes |
| `notifications.read` | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Yes |

---

## 3. Non-Negotiable Security & RLS Invariants

1. **Zero Student/Guardian Access to Raw `marks` & `marks_change_history`:** Students and Guardians have zero `SELECT` privileges via RLS on `marks`, `marks_staging_records`, `marks_import_batches`, and `marks_change_history`. They inspect published subject marks strictly through `results` + `result_subjects` (`is_published = TRUE`).
2. **Privilege Escalation Prevention:**
   - `POST /api/v1/auth/register` strictly assigns `Student` (or unlinked `Guardian`) and rejects client-supplied `role`, `roles`, `role_id`, `role_slug`, `student_id`, or `institution_id` with HTTP `403` / `422`.
   - `College Administrator` cannot assign, modify, or revoke the `Super Administrator` role (`403`).
3. **PostgreSQL `WITH CHECK` Transitions:**
   - Faculty `marks` `INSERT` requires `workflow_status = 'DRAFT'`; `UPDATE` requires `USING (workflow_status = 'DRAFT') WITH CHECK (workflow_status IN ('DRAFT', 'SUBMITTED'))` within assigned `course_offering` or `exam_component`.
   - HOD `marks` `UPDATE` requires `USING (workflow_status = 'SUBMITTED') WITH CHECK (workflow_status IN ('SUBMITTED', 'VERIFIED'))` within HOD `department_id`.
4. **Auditor Immutability:** `Auditor` has zero write permissions on domain tables (only allowed to update own safe `profiles` fields and password).
5. **IDOR Protection:** All parameterized endpoints resolve entity ownership/department/offering scope on the server before querying or mutating, backed simultaneously by PostgreSQL RLS claims (`request.jwt.claims`).

# RBAC Matrix & Row-Level Security Specification — CampusCore

Authorization in CampusCore is enforced in **two independent layers**:
1. **FastAPI Route Dependencies:** Verify HS256 JWT, load active `user_roles` & `permissions` from PostgreSQL, and enforce scope checks before querying.
2. **PostgreSQL Row Level Security (`FORCE ROW LEVEL SECURITY`):** Queries execute under non-superuser `campuscore_app` (`NOBYPASSRLS`) with transaction-scoped `SET LOCAL ROLE authenticated` and `request.jwt.claims`.

---

## 1. Role Definitions & Boundaries

| Role Name | Slug | Scope | Core Access | Explicit Restrictions |
|---|---|---|---|---|
| `Super Administrator` | `super_administrator` | Global | Full access to all modules, role assignments, institutional settings, and audit logs | None |
| `College Administrator` | `college_administrator` | Institution | Academic structure, student/faculty directories, exams & grade scheme management (`exams.manage`), non-superadmin users, reports, audit logs | Cannot assign or revoke `Super Administrator`; cannot enter/verify/lock marks or calculate/approve/publish results |
| `Examination Controller` | `examination_controller` | Institution | Exams, components, grade schemes (`exams.manage`), marks verify/lock/correct, result calculation/approval/publication/revision/archival, rankings, revaluations, reports | Cannot enter/import/submit raw `DRAFT` marks; cannot manage `Super Administrator` role |
| `Department HOD` | `department_hod` | Assigned `department_id` | Department academic read, dept students/faculty (`create`/`update`/`export`), dept marks verify (`SUBMITTED -> VERIFIED`), dept result preview/verify, dept ranking preview, revaluation review, dept reports | Blocked from other departments; cannot archive/import directories, compute official rankings, publish institutional results, or manage system users |
| `Faculty` | `faculty` | Assigned `course_offerings` / `exam_components` | View enrolled roster, enter/import/submit `DRAFT` marks for assigned subjects, view assigned subject result summaries & course reports | Cannot view/edit unassigned offerings; cannot edit `SUBMITTED`/`VERIFIED`/`LOCKED` marks; cannot approve/publish results |
| `Student` | `student` | Self (`students.profile_id = auth.uid()`) | View own profile, exam registrations, **published** results/transcripts, official toppers, own PDFs, submit revaluation on own published subjects | Zero access to raw `marks` or `marks_change_history`, other students' data, or unpublished results |
| `Guardian` | `guardian` | Verified `student_guardians` | View verified linked students' profiles, **published** results, official toppers, download linked marksheets, read own notifications | Cannot submit marks/revaluations; cannot view unlinked students or unpublished results |
| `Auditor` | `auditor` | Institution (Read-Only) | Read-only access to `audit_logs`, academic records, students, faculty, exams, marks, results, rankings, revaluations, reports | Zero write/mutation permissions on domain tables |

---

## 2. Permission Matrix Summary (`supabase/seed.sql`)

- **User & Security:** `users.read`, `users.manage`, `roles.assign`, `audit.read`
- **Academic:** `academic.read` (also covers reading `/api/v1/grade-schemes`), `academic.manage`
- **Students & Faculty:** `students.read`, `students.create`, `students.update`, `students.archive`, `students.import`, `students.export`, `faculty.read`, `faculty.create`, `faculty.update`, `faculty.archive`, `faculty.import`, `faculty.export`
- **Exams & Grade Schemes:** `exams.read`, `exams.manage` (covers examination configs, eligibility, and `POST`/`PATCH`/`PUT` on `/api/v1/grade-schemes`)
- **Marks:** `marks.read`, `marks.enter`, `marks.import`, `marks.submit`, `marks.verify`, `marks.lock`, `marks.correct`
- **Results, Rankings, Revaluations & Reports:** `results.read`, `results.preview`, `results.calculate`, `results.verify`, `results.approve`, `results.publish`, `results.revise`, `results.archive`, `rankings.read`, `rankings.preview`, `rankings.compute`, `revaluation.read`, `revaluation.create`, `revaluation.review`, `revaluation.approve`, `revaluation.apply`, `reports.generate`, `reports.download`, `notifications.read`

For the full cell-by-cell permission table and RLS `WITH CHECK` transition invariants, see [`docs/planning/05_ROLE_PERMISSION_MATRIX.md`](docs/planning/05_ROLE_PERMISSION_MATRIX.md).

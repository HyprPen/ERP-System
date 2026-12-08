# 04 — Initial PostgreSQL Schema & Relationship Plan

All schema objects are managed exclusively via **9 numbered Supabase CLI SQL migrations** under `supabase/migrations/` and populated by `supabase/seed.sql`. Every domain table uses `UUID PRIMARY KEY DEFAULT gen_random_uuid()`, `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`, `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()`, explicit foreign keys, unique constraints, and `FORCE ROW LEVEL SECURITY`.

---

## 1. Migration Sequence Plan

| Migration File | Purpose | Tables Created |
|---|---|---|
| `20260101000001_supabase_compat_stubs.sql` | Guarded `auth` & `storage` schemas, `auth.users` stub (only if absent), `auth.uid()`, `auth.role()`, `anon`/`authenticated`/`service_role` roles, grants | — |
| `20260101000002_core_rbac_profiles.sql` | Institutions, user profiles, 8 roles, granular permissions, role-permissions, scoped user roles, local auth tokens | 7 (`institutions`, `profiles`, `roles`, `permissions`, `role_permissions`, `user_roles`, `auth_tokens`) |
| `20260101000003_academic_structure.sql` | Multi-session hierarchy & deferred FKs from `user_roles.department_id` | 8 (`departments`, `programs`, `academic_years`, `semesters`, `batches`, `sections`, `courses`, `course_offerings`) |
| `20260101000004_students_faculty_enrollments.sql` | Academic personas separated from `profiles`, guardian links, progression history, faculty & enrollments; links `course_offerings.faculty_id` | 5 (`students`, `student_guardians`, `student_academic_history`, `faculty`, `enrollments`) |
| `20260101000005_exams_and_marks.sql` | Exams, weighted components, registrations, 2-step bulk import staging, marks & immutable change history | 7 (`exams`, `exam_components`, `exam_registrations`, `marks_import_batches`, `marks_staging_records`, `marks`, `marks_change_history`) |
| `20260101000006_grading_results_revisions.sql` | Configurable grading schemes & gapless bands, publications, results, subject breakdowns, immutable post-pub revisions; links `course_offerings.grade_scheme_id` | 6 (`grade_schemes`, `grade_bands`, `result_publications`, `results`, `result_subjects`, `result_revisions`) |
| `20260101000007_revaluation_ranking_audit_files.sql` | Revaluation workflow, merit ranking runs/entries, persistent `async_jobs`, append-only `audit_logs`, `notifications`, `file_assets` | 7 (`revaluation_requests`, `ranking_runs`, `ranking_entries`, `async_jobs`, `audit_logs`, `notifications`, `file_assets`) |
| `20260101000008_indexes_and_constraints.sql` | Composite query indexes, `updated_at` triggers, immutability triggers (`DELETE` block + published result overwrite guard), marks check constraints | — |
| `20260101000009_rls_policies.sql` | `SECURITY DEFINER` scope helper functions, `ENABLE` + `FORCE ROW LEVEL SECURITY` on all 40 tables, `service_role_all` + role-scoped RLS policies, final default privilege grants | — |

**Total Domain Tables:** `7 + 8 + 5 + 7 + 6 + 7 = 40`.

---

## 2. Critical Constraints & Relational Invariants

1. **Identity Separation:** `auth.users` & `public.profiles` store login credentials, email verification, and theme preferences. `public.students` and `public.faculty` store institutional academic identities and link via nullable `UNIQUE` `profile_id` FKs.
2. **Unique Keys:**
   - `institutions.code`, `profiles.email`, `roles.name`, `roles.slug`, `permissions.code`
   - `user_roles`: `UNIQUE NULLS NOT DISTINCT (profile_id, role_id, institution_id, department_id)`
   - `departments(institution_id, code)`, `programs(institution_id, code)`, `academic_years(institution_id, code)`
   - `semesters`: `UNIQUE NULLS NOT DISTINCT (institution_id, academic_year_id, program_id, semester_number)`
   - `batches(program_id, name)`, `sections(batch_id, name)`, `courses(institution_id, code)`
   - `course_offerings`: `UNIQUE NULLS NOT DISTINCT (course_id, program_id, academic_year_id, semester_id, batch_id, section_id)`
   - `students(institution_id, student_uid)`, `students(institution_id, registration_number)`, `faculty(institution_id, faculty_code)`
   - `enrollments(student_id, course_offering_id)`
   - `exams(institution_id, exam_code)`, `exam_components(exam_id, course_offering_id, component_type, name)`, `exam_registrations(exam_id, student_id, course_offering_id)`
   - `marks(exam_registration_id, exam_component_id)`
   - `grade_schemes`: `UNIQUE NULLS NOT DISTINCT (institution_id, program_id, academic_year_id, code, version)`
   - `results(student_id, exam_id)`, `result_subjects(result_id, course_offering_id)`, `result_revisions(result_id, revision_no)`
3. **Domain Check Constraints:**
   - `courses.credits > 0`, `exam_components.max_marks > 0`, `passing_marks BETWEEN 0 AND max_marks`, `weight_percentage BETWEEN 0 AND 100`.
   - `marks`: `marks_obtained >= 0` AND `(is_absent = true AND marks_obtained IS NULL) OR (is_absent = false)`.
   - `grade_bands`: `min_percentage >= 0 AND max_percentage <= 100 AND min_percentage <= max_percentage`.
4. **Database Triggers (`20260101000008_indexes_and_constraints.sql`):**
   - `prevent_immutable_delete()` on `audit_logs`, `marks_change_history`, `result_revisions` (raises exception on `DELETE`; `audit_logs` also blocks `UPDATE`).
   - `guard_published_result_mutation()` on `results`: blocks any `UPDATE` where `OLD.is_published = true` unless `current_setting('app.allow_published_revision', true) = 'true'` (transaction-local GUC set only by the revision transaction).
   - `touch_updated_at()` on mutable tables.

---

## 3. Dual-Mode Role & Connection Hygiene

- **Migrations (`postgres` superuser):** Executed exclusively by `scripts/apply-migrations.ps1` or `supabase db reset`.
- **Runtime (`campuscore_app`):** `NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS LOGIN`. Granted membership in `anon`, `authenticated`, `service_role`.
- **Connection Pooling:** Every SQLAlchemy checkout/checkin/reset executes `RESET ROLE; RESET request.jwt.claims; RESET app.allow_published_revision;` so pooled sessions never bleed roles or revision flags across requests.

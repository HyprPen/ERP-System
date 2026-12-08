# Database Schema — CampusCore PostgreSQL Architecture

CampusCore defines **40 normalized PostgreSQL tables** across 9 numbered Supabase CLI SQL migrations (`supabase/migrations/20260101000001_*.sql` through `20260101000009_*.sql`). All domain tables use `UUID PRIMARY KEY DEFAULT gen_random_uuid()`, `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`, `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()`, explicit foreign keys, unique constraints, and `FORCE ROW LEVEL SECURITY`.

---

## 1. Migration Catalog

| Order | Migration File | Scope |
|---|---|---|
| 1 | `20260101000001_supabase_compat_stubs.sql` | Guarded `auth` & `storage` schemas, `auth.users` stub (if absent), `auth.uid()`, `auth.role()`, `anon`/`authenticated`/`service_role` roles, grants |
| 2 | `20260101000002_core_rbac_profiles.sql` | Core identity, RBAC & local auth token tables (7 tables) |
| 3 | `20260101000003_academic_structure.sql` | Multi-session academic structure (8 tables) + `user_roles.department_id` FK |
| 4 | `20260101000004_students_faculty_enrollments.sql` | Students, guardians, progression history, faculty, enrollments (5 tables) + `course_offerings.faculty_id` FK |
| 5 | `20260101000005_exams_and_marks.sql` | Exams, components, registrations, 2-step import staging, marks & change history (7 tables) |
| 6 | `20260101000006_grading_results_revisions.sql` | Grade schemes/bands, publications, results, subject results, revisions (6 tables) + `course_offerings.grade_scheme_id` FK |
| 7 | `20260101000007_revaluation_ranking_audit_files.sql` | Revaluations, ranking runs/entries, async jobs, audit logs, notifications, file assets (7 tables) |
| 8 | `20260101000008_indexes_and_constraints.sql` | Composite indexes, `updated_at` triggers, immutability triggers, domain check constraints |
| 9 | `20260101000009_rls_policies.sql` | `SECURITY DEFINER` helpers, `ENABLE` + `FORCE ROW LEVEL SECURITY` on all 40 tables, `service_role_all` + role policies, default privilege grants |

---

## 2. Complete 40-Table Dictionary

### A. Core Identity, RBAC & Auth Support (7 Tables)
1. **`institutions`**: `id`, `code` (UNIQUE), `name`, `short_name`, `address`, `contact_email`, `contact_phone`, `website`, `logo_file_id`, `grading_policy_notes`, `is_active`.
2. **`profiles`**: `id` (PK & FK -> `auth.users`), `institution_id`, `email` (UNIQUE), `full_name`, `phone`, `avatar_file_id`, `status` (`ACTIVE|INACTIVE|SUSPENDED`), `email_verified`, `preferred_theme` (`light|dark|system`).
3. **`roles`**: `id`, `name` (UNIQUE), `slug` (UNIQUE), `description`, `is_system`.
4. **`permissions`**: `id`, `code` (UNIQUE), `module`, `description`.
5. **`role_permissions`** *(supporting)*: `id`, `role_id`, `permission_id`, UNIQUE(`role_id`, `permission_id`).
6. **`user_roles`**: `id`, `profile_id`, `role_id`, `institution_id`, `department_id`, `assigned_by`, `is_active`, UNIQUE NULLS NOT DISTINCT(`profile_id`, `role_id`, `institution_id`, `department_id`).
7. **`auth_tokens`** *(supporting)*: `id`, `profile_id`, `token_type` (`REFRESH|EMAIL_VERIFY|PASSWORD_RESET`), `token_hash` (UNIQUE), `expires_at`, `used_at`.

### B. Multi-Session Academic Structure (8 Tables)
8. **`departments`**: `id`, `institution_id`, `code`, `name`, `hod_profile_id`, `is_active`, UNIQUE(`institution_id`, `code`).
9. **`programs`**: `id`, `institution_id`, `department_id`, `code`, `name`, `degree_type` (`UG|PG|DIPLOMA|PHD`), `duration_semesters`, `total_credits`, `is_active`, UNIQUE(`institution_id`, `code`).
10. **`academic_years`**: `id`, `institution_id`, `name`, `code`, `start_date`, `end_date`, `is_current`, `is_active`, UNIQUE(`institution_id`, `code`).
11. **`semesters`**: `id`, `institution_id`, `academic_year_id`, `program_id`, `semester_number` (`>= 1`), `name`, `start_date`, `end_date`, `status` (`PLANNED|ACTIVE|CLOSED`), UNIQUE NULLS NOT DISTINCT(`institution_id`, `academic_year_id`, `program_id`, `semester_number`).
12. **`batches`**: `id`, `institution_id`, `program_id`, `name`, `admission_year`, `is_active`, UNIQUE(`program_id`, `name`).
13. **`sections`**: `id`, `batch_id`, `name`, `capacity`, `is_active`, UNIQUE(`batch_id`, `name`).
14. **`courses`**: `id`, `institution_id`, `department_id`, `code`, `title`, `credits` (`> 0`), `course_type` (`CORE|ELECTIVE|LAB|PROJECT`), `max_marks`, `passing_percentage`, `is_active`, UNIQUE(`institution_id`, `code`).
15. **`course_offerings`**: `id`, `institution_id`, `course_id`, `department_id`, `program_id`, `academic_year_id`, `semester_id`, `batch_id`, `section_id`, `faculty_id`, `grade_scheme_id`, `is_active`, UNIQUE NULLS NOT DISTINCT(`course_id`, `program_id`, `academic_year_id`, `semester_id`, `batch_id`, `section_id`).

### C. Students, Guardians, Faculty & Enrollments (5 Tables)
16. **`students`**: `id`, `institution_id`, `profile_id` (UNIQUE nullable), `student_uid`, `registration_number`, `roll_number`, `full_name`, `email`, `phone`, `date_of_birth`, `gender`, `photo_file_id`, `department_id`, `program_id`, `academic_year_id`, `current_semester_id`, `batch_id`, `section_id`, `enrollment_status` (`ACTIVE|PROBATION|GRADUATED|SUSPENDED|ARCHIVED`), `admission_date`, `is_archived`.
17. **`student_guardians`** *(supporting)*: `id`, `student_id`, `guardian_profile_id`, `relationship` (`FATHER|MOTHER|GUARDIAN`), `is_verified`, UNIQUE(`student_id`, `guardian_profile_id`).
18. **`student_academic_history`** *(supporting)*: `id`, `student_id`, `academic_year_id`, `semester_id`, `program_id`, `batch_id`, `section_id`, `progression_status` (`ENROLLED|PROMOTED|DETAINED|GRADUATED|WITHDRAWN`), `remarks`, `recorded_by`.
19. **`faculty`**: `id`, `institution_id`, `profile_id` (UNIQUE nullable), `faculty_code`, `full_name`, `email`, `phone`, `department_id`, `designation`, `qualification`, `account_status` (`ACTIVE|INACTIVE|ARCHIVED`), `is_archived`.
20. **`enrollments`**: `id`, `student_id`, `course_offering_id`, `academic_year_id`, `semester_id`, `enrollment_type` (`REGULAR|BACKLOG|IMPROVEMENT`), `status` (`ENROLLED|DROPPED|COMPLETED`), UNIQUE(`student_id`, `course_offering_id`).

### D. Examinations & Marks (7 Tables)
21. **`exams`**: `id`, `institution_id`, `name`, `exam_code`, `exam_type` (`REGULAR|MID_SEM|END_SEM|SUPPLEMENTARY|SPECIAL`), `academic_year_id`, `semester_id`, `department_id`, `program_id`, `course_offering_id`, `marks_entry_deadline`, `eligibility_min_attendance_pct`, `status` (`DRAFT|SCHEDULED|ONGOING|MARKS_ENTRY|VERIFICATION|COMPLETED|ARCHIVED`), `created_by`, UNIQUE(`institution_id`, `exam_code`).
22. **`exam_components`**: `id`, `exam_id`, `course_offering_id`, `component_type` (`INTERNAL_ASSESSMENT|MID_SEMESTER|END_SEMESTER|PRACTICAL|LABORATORY|VIVA|PROJECT`), `name`, `max_marks` (`> 0`), `passing_marks` (`0..max_marks`), `weight_percentage` (`0..100`), `is_mandatory_to_pass`, `assigned_faculty_id`, `display_order`, UNIQUE(`exam_id`, `course_offering_id`, `component_type`, `name`).
23. **`exam_registrations`**: `id`, `exam_id`, `student_id`, `course_offering_id`, `hall_ticket_number`, `is_eligible`, `ineligibility_reason`, `registration_status` (`REGISTERED|DEBARRED|ABSENT|MALPRACTICE|WITHHELD`), UNIQUE(`exam_id`, `student_id`, `course_offering_id`).
24. **`marks_import_batches`** *(supporting)*: `id`, `exam_id`, `course_offering_id`, `exam_component_id`, `file_asset_id`, `uploaded_by`, `column_mapping` (JSONB), `status` (`UPLOADED|STAGED|VALIDATED|COMMITTED|FAILED|CANCELLED`), `total_rows`, `valid_rows`, `error_rows`, `validation_summary` (JSONB), `committed_at`.
25. **`marks_staging_records`** *(supporting)*: `id`, `batch_id` (ON DELETE CASCADE), `row_number`, `raw_payload` (JSONB), `resolved_student_id`, `resolved_registration_id`, `resolved_component_id`, `parsed_marks`, `is_absent`, `validation_status` (`VALID|ERROR`), `validation_errors` (JSONB).
26. **`marks`**: `id`, `exam_registration_id`, `exam_component_id`, `marks_obtained`, `is_absent`, `remarks`, `workflow_status` (`DRAFT|SUBMITTED|VERIFIED|LOCKED`), `entered_by`, `submitted_by`, `submitted_at`, `verified_by`, `verified_at`, `locked_by`, `locked_at`, UNIQUE(`exam_registration_id`, `exam_component_id`).
27. **`marks_change_history`** *(supporting, immutable)*: `id`, `mark_id` (ON DELETE RESTRICT), `exam_registration_id`, `exam_component_id`, `action` (`CREATE|UPDATE|SUBMIT|VERIFY|LOCK|UNLOCK|CORRECT`), `old_marks`, `new_marks`, `old_is_absent`, `new_is_absent`, `old_status`, `new_status`, `reason`, `changed_by`, `changed_at`.

### E. Grading Schemes, Results, Publications & Revisions (6 Tables)
28. **`grade_schemes`**: `id`, `institution_id`, `program_id`, `academic_year_id`, `name`, `code`, `version`, `rounding_scale`, `rounding_mode` (`ROUND_HALF_UP`), `pass_percentage`, `is_default`, `is_active`, UNIQUE NULLS NOT DISTINCT(`institution_id`, `program_id`, `academic_year_id`, `code`, `version`).
29. **`grade_bands`**: `id`, `grade_scheme_id` (ON DELETE CASCADE), `min_percentage`, `max_percentage`, `grade_letter`, `grade_point`, `is_pass`, `remarks`, `display_order`.
30. **`result_publications`**: `id`, `institution_id`, `exam_id`, `academic_year_id`, `semester_id`, `department_id`, `program_id`, `title`, `lifecycle_status` (`DRAFT|SUBMITTED|VERIFIED|CALCULATED|APPROVED|PUBLISHED|ARCHIVED`), `scheduled_publish_at`, `published_at`, `approved_by`, `published_by`, `notes`.
31. **`results`**: `id`, `institution_id`, `student_id`, `exam_id`, `academic_year_id`, `semester_id`, `department_id`, `program_id`, `batch_id`, `section_id`, `publication_id`, `total_marks_obtained`, `max_total_marks`, `percentage`, `sgpa`, `cgpa`, `credits_attempted`, `credits_earned`, `backlog_count`, `result_status` (`PASS|FAIL|ABSENT|WITHHELD|INCOMPLETE|MALPRACTICE`), `lifecycle_status` (`DRAFT|SUBMITTED|VERIFIED|CALCULATED|APPROVED|PUBLISHED|ARCHIVED`), `is_published`, `published_at`, `calculation_version`, `grading_scheme_id`, `grading_scheme_version`, `calculated_at`, `academic_context` (JSONB), `current_revision_no`, UNIQUE(`student_id`, `exam_id`).
32. **`result_subjects`**: `id`, `result_id` (ON DELETE CASCADE), `course_offering_id`, `course_id`, `exam_registration_id`, `raw_marks_obtained`, `raw_max_marks`, `weighted_percentage`, `grade_letter`, `grade_point`, `credits`, `credits_earned`, `component_breakdown` (JSONB), `subject_status` (`PASS|FAIL|ABSENT|WITHHELD|INCOMPLETE|MALPRACTICE`), `is_backlog`, UNIQUE(`result_id`, `course_offering_id`).
33. **`result_revisions`** *(immutable)*: `id`, `result_id` (ON DELETE RESTRICT), `revision_no`, `previous_snapshot` (JSONB), `new_snapshot` (JSONB), `reason`, `revaluation_request_id`, `changed_by`, `changed_at`, UNIQUE(`result_id`, `revision_no`).

### F. Revaluation, Rankings, Async Jobs, Audit, Notifications & Storage (7 Tables)
34. **`revaluation_requests`**: `id`, `result_id`, `result_subject_id`, `student_id`, `requested_by`, `request_type` (`REVALUATION|RETOTALING|CORRECTION`), `reason`, `status` (`PENDING|UNDER_REVIEW|APPROVED|REJECTED|APPLIED`), `reviewed_by`, `reviewed_at`, `reviewer_remarks`, `revised_marks_payload` (JSONB).
35. **`ranking_runs`** *(supporting)*: `id`, `institution_id`, `exam_id`, `academic_year_id`, `semester_id`, `scope_type` (`OVERALL_SEMESTER|DEPARTMENT|PROGRAM_CLASS|SECTION|SUBJECT|BATCH|EXAM|HISTORICAL`), `scope_id`, `criteria` (`SGPA|CGPA|PERCENTAGE|TOTAL_MARKS|SUBJECT_MARKS`), `tie_break_policy` (`COMPETITION|DENSE|SECONDARY_PERCENTAGE`), `is_preview`, `is_official`, `computed_by`, `computed_at`.
36. **`ranking_entries`** *(supporting)*: `id`, `ranking_run_id` (ON DELETE CASCADE), `student_id`, `result_id`, `rank_position`, `score_value`, `tie_count`, `metadata` (JSONB).
37. **`async_jobs`** *(supporting)*: `id`, `institution_id`, `job_type` (`REPORT_PDF|EXPORT_CSV|EXPORT_XLSX|RESULT_CALC|SCHEDULED_PUBLISH`), `status` (`PENDING|RUNNING|COMPLETED|FAILED`), `requested_by`, `payload` (JSONB), `result_file_asset_id`, `result_metadata` (JSONB), `error_message`, `started_at`, `completed_at`.
38. **`audit_logs`** *(append-only)*: `id`, `actor_profile_id`, `actor_email`, `actor_role`, `action`, `resource_type`, `resource_id`, `department_id`, `status` (`SUCCESS|DENIED|ERROR`), `metadata` (JSONB), `ip_address`, `user_agent`, `created_at`.
39. **`notifications`**: `id`, `recipient_profile_id` (ON DELETE CASCADE), `title`, `message`, `category` (`RESULT|MARKS|REVALUATION|SYSTEM|EXAM`), `link_url`, `is_read`, `read_at`.
40. **`file_assets`**: `id`, `institution_id`, `bucket` (`reports|imports|avatars`), `storage_path` (UNIQUE), `original_filename`, `mime_type`, `size_bytes`, `checksum_sha256`, `visibility` (`PRIVATE|INSTITUTION`), `owner_profile_id`, `entity_type`, `entity_id`.

---

## 3. Immutability & RLS Summary
- **Triggers:** `DELETE` is blocked on `audit_logs`, `marks_change_history`, and `result_revisions`; silent updates to `PUBLISHED` `results` are blocked unless `app.allow_published_revision = 'true'` is set inside the revision transaction.
- **RLS:** `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` are enabled on all 40 tables, with explicit `service_role_all` policies and strict role/scope policies evaluated under `campuscore_app` (`NOBYPASSRLS`).

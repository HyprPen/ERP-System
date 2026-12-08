-- 20260101000008_indexes_and_constraints.sql
-- Performance indexes, immutability triggers, published-result overwrite guard, updated_at triggers, and role grants.

-- =============================================================================
-- 1. Performance Indexes
-- =============================================================================

-- Core RBAC & Profiles
CREATE INDEX idx_profiles_institution_id ON public.profiles (institution_id);
CREATE INDEX idx_profiles_status ON public.profiles (status);
CREATE INDEX idx_role_permissions_role_id ON public.role_permissions (role_id);
CREATE INDEX idx_role_permissions_permission_id ON public.role_permissions (permission_id);
CREATE INDEX idx_user_roles_profile_id ON public.user_roles (profile_id);
CREATE INDEX idx_user_roles_role_id ON public.user_roles (role_id);
CREATE INDEX idx_user_roles_department_id ON public.user_roles (department_id);
CREATE INDEX idx_user_roles_active ON public.user_roles (profile_id, is_active);
CREATE INDEX idx_auth_tokens_profile_type ON public.auth_tokens (profile_id, token_type);
CREATE INDEX idx_auth_tokens_expires_at ON public.auth_tokens (expires_at);

-- Academic Structure
CREATE INDEX idx_departments_institution_id ON public.departments (institution_id);
CREATE INDEX idx_departments_hod_profile_id ON public.departments (hod_profile_id);
CREATE INDEX idx_programs_institution_dept ON public.programs (institution_id, department_id);
CREATE INDEX idx_academic_years_institution_current ON public.academic_years (institution_id, is_current);
CREATE INDEX idx_semesters_year_program ON public.semesters (academic_year_id, program_id);
CREATE INDEX idx_semesters_status ON public.semesters (status);
CREATE INDEX idx_batches_institution_program ON public.batches (institution_id, program_id);
CREATE INDEX idx_sections_batch_id ON public.sections (batch_id);
CREATE INDEX idx_courses_institution_dept ON public.courses (institution_id, department_id);
CREATE INDEX idx_courses_title ON public.courses (title);
CREATE INDEX idx_course_offerings_faculty_id ON public.course_offerings (faculty_id);
CREATE INDEX idx_course_offerings_semester_dept ON public.course_offerings (semester_id, department_id);
CREATE INDEX idx_course_offerings_course_id ON public.course_offerings (course_id);
CREATE INDEX idx_course_offerings_program_batch ON public.course_offerings (program_id, batch_id);

-- Students, Guardians, History, Faculty & Enrollments
CREATE INDEX idx_students_institution_dept ON public.students (institution_id, department_id);
CREATE INDEX idx_students_program_batch_section ON public.students (program_id, batch_id, section_id);
CREATE INDEX idx_students_current_semester ON public.students (current_semester_id);
CREATE INDEX idx_students_enrollment_status ON public.students (enrollment_status, is_archived);
CREATE INDEX idx_students_roll_number ON public.students (roll_number);
CREATE INDEX idx_students_full_name ON public.students (full_name);
CREATE INDEX idx_students_email ON public.students (email);
CREATE INDEX idx_student_guardians_guardian_verified ON public.student_guardians (guardian_profile_id, is_verified);
CREATE INDEX idx_student_guardians_student_id ON public.student_guardians (student_id);
CREATE INDEX idx_student_academic_history_student_id ON public.student_academic_history (student_id);
CREATE INDEX idx_student_academic_history_year_sem ON public.student_academic_history (academic_year_id, semester_id);
CREATE INDEX idx_faculty_institution_dept ON public.faculty (institution_id, department_id);
CREATE INDEX idx_faculty_status ON public.faculty (account_status, is_archived);
CREATE INDEX idx_faculty_full_name ON public.faculty (full_name);
CREATE INDEX idx_faculty_email ON public.faculty (email);
CREATE INDEX idx_enrollments_student_id ON public.enrollments (student_id);
CREATE INDEX idx_enrollments_course_offering_id ON public.enrollments (course_offering_id);
CREATE INDEX idx_enrollments_year_sem ON public.enrollments (academic_year_id, semester_id);

-- Exams & Marks
CREATE INDEX idx_exams_institution_status ON public.exams (institution_id, status);
CREATE INDEX idx_exams_year_sem ON public.exams (academic_year_id, semester_id);
CREATE INDEX idx_exams_department_program ON public.exams (department_id, program_id);
CREATE INDEX idx_exam_components_exam_offering ON public.exam_components (exam_id, course_offering_id);
CREATE INDEX idx_exam_components_assigned_faculty ON public.exam_components (assigned_faculty_id);
CREATE INDEX idx_exam_registrations_exam_id ON public.exam_registrations (exam_id);
CREATE INDEX idx_exam_registrations_student_id ON public.exam_registrations (student_id);
CREATE INDEX idx_exam_registrations_offering_id ON public.exam_registrations (course_offering_id);
CREATE INDEX idx_exam_registrations_status ON public.exam_registrations (registration_status);
CREATE INDEX idx_marks_import_batches_exam_offering ON public.marks_import_batches (exam_id, course_offering_id);
CREATE INDEX idx_marks_import_batches_status ON public.marks_import_batches (status);
CREATE INDEX idx_marks_staging_records_batch_status ON public.marks_staging_records (batch_id, validation_status);
CREATE INDEX idx_marks_registration_id ON public.marks (exam_registration_id);
CREATE INDEX idx_marks_component_id ON public.marks (exam_component_id);
CREATE INDEX idx_marks_workflow_status ON public.marks (workflow_status);
CREATE INDEX idx_marks_change_history_mark_id ON public.marks_change_history (mark_id, changed_at DESC);
CREATE INDEX idx_marks_change_history_reg_comp ON public.marks_change_history (exam_registration_id, exam_component_id);

-- Grading, Results & Revisions
CREATE INDEX idx_grade_schemes_institution_active ON public.grade_schemes (institution_id, is_active, is_default);
CREATE INDEX idx_grade_bands_scheme_order ON public.grade_bands (grade_scheme_id, display_order);
CREATE INDEX idx_result_publications_exam_status ON public.result_publications (exam_id, lifecycle_status);
CREATE INDEX idx_result_publications_scheduled ON public.result_publications (lifecycle_status, scheduled_publish_at)
  WHERE scheduled_publish_at IS NOT NULL;
CREATE INDEX idx_results_student_published ON public.results (student_id, is_published);
CREATE INDEX idx_results_exam_status ON public.results (exam_id, lifecycle_status, result_status);
CREATE INDEX idx_results_dept_program_sem ON public.results (department_id, program_id, semester_id);
CREATE INDEX idx_results_publication_id ON public.results (publication_id);
CREATE INDEX idx_result_subjects_result_id ON public.result_subjects (result_id);
CREATE INDEX idx_result_subjects_course_offering ON public.result_subjects (course_offering_id);
CREATE INDEX idx_result_subjects_course_id ON public.result_subjects (course_id);
CREATE INDEX idx_result_revisions_result_id ON public.result_revisions (result_id, changed_at DESC);

-- Revaluation, Rankings, Files, Async Jobs, Audit & Notifications
CREATE INDEX idx_revaluation_requests_result_id ON public.revaluation_requests (result_id);
CREATE INDEX idx_revaluation_requests_student_status ON public.revaluation_requests (student_id, status);
CREATE INDEX idx_ranking_runs_exam_scope ON public.ranking_runs (exam_id, scope_type, is_official);
CREATE INDEX idx_ranking_runs_year_sem ON public.ranking_runs (academic_year_id, semester_id);
CREATE INDEX idx_ranking_entries_run_rank ON public.ranking_entries (ranking_run_id, rank_position);
CREATE INDEX idx_ranking_entries_student_id ON public.ranking_entries (student_id);
CREATE INDEX idx_file_assets_owner ON public.file_assets (owner_profile_id);
CREATE INDEX idx_file_assets_entity ON public.file_assets (entity_type, entity_id);
CREATE INDEX idx_file_assets_bucket ON public.file_assets (bucket);
CREATE INDEX idx_async_jobs_requested_by_status ON public.async_jobs (requested_by, status, created_at DESC);
CREATE INDEX idx_async_jobs_status_created ON public.async_jobs (status, created_at DESC);
CREATE INDEX idx_audit_logs_actor_created ON public.audit_logs (actor_profile_id, created_at DESC);
CREATE INDEX idx_audit_logs_resource ON public.audit_logs (resource_type, resource_id);
CREATE INDEX idx_audit_logs_department_created ON public.audit_logs (department_id, created_at DESC);
CREATE INDEX idx_audit_logs_created_at ON public.audit_logs (created_at DESC);
CREATE INDEX idx_notifications_recipient_unread ON public.notifications (recipient_profile_id, is_read, created_at DESC);

-- =============================================================================
-- 2. Immutability & Published Result Guards
-- =============================================================================

CREATE OR REPLACE FUNCTION public.prevent_immutable_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'Table % is immutable; % operations are prohibited', TG_TABLE_NAME, TG_OP
    USING ERRCODE = '42501';
END;
$$;

CREATE TRIGGER trg_audit_logs_immutable
  BEFORE UPDATE OR DELETE ON public.audit_logs
  FOR EACH ROW
  EXECUTE FUNCTION public.prevent_immutable_mutation();

CREATE TRIGGER trg_marks_change_history_immutable
  BEFORE UPDATE OR DELETE ON public.marks_change_history
  FOR EACH ROW
  EXECUTE FUNCTION public.prevent_immutable_mutation();

CREATE TRIGGER trg_result_revisions_immutable
  BEFORE UPDATE OR DELETE ON public.result_revisions
  FOR EACH ROW
  EXECUTE FUNCTION public.prevent_immutable_mutation();

CREATE OR REPLACE FUNCTION public.guard_published_result_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
  allow_rev TEXT;
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF OLD.is_published = true OR OLD.lifecycle_status IN ('PUBLISHED', 'ARCHIVED') THEN
      RAISE EXCEPTION 'Published or archived result rows cannot be deleted'
        USING ERRCODE = '42501';
    END IF;
    RETURN OLD;
  END IF;

  IF TG_OP = 'UPDATE' AND OLD.is_published = true THEN
    allow_rev := COALESCE(current_setting('app.allow_published_revision', true), '');
    IF allow_rev = 'true' THEN
      RETURN NEW;
    END IF;

    -- Allow archival status transition only if all result values and publication metadata remain identical.
    IF OLD.lifecycle_status = 'PUBLISHED'
       AND NEW.lifecycle_status = 'ARCHIVED'
       AND NEW.is_published = true
       AND NEW.student_id = OLD.student_id
       AND NEW.exam_id = OLD.exam_id
       AND NEW.total_marks_obtained IS NOT DISTINCT FROM OLD.total_marks_obtained
       AND NEW.max_total_marks IS NOT DISTINCT FROM OLD.max_total_marks
       AND NEW.percentage IS NOT DISTINCT FROM OLD.percentage
       AND NEW.sgpa IS NOT DISTINCT FROM OLD.sgpa
       AND NEW.cgpa IS NOT DISTINCT FROM OLD.cgpa
       AND NEW.credits_attempted IS NOT DISTINCT FROM OLD.credits_attempted
       AND NEW.credits_earned IS NOT DISTINCT FROM OLD.credits_earned
       AND NEW.backlog_count IS NOT DISTINCT FROM OLD.backlog_count
       AND NEW.result_status IS NOT DISTINCT FROM OLD.result_status
       AND NEW.published_at IS NOT DISTINCT FROM OLD.published_at
       AND NEW.grading_scheme_id IS NOT DISTINCT FROM OLD.grading_scheme_id
       AND NEW.grading_scheme_version IS NOT DISTINCT FROM OLD.grading_scheme_version
       AND NEW.current_revision_no IS NOT DISTINCT FROM OLD.current_revision_no
    THEN
      RETURN NEW;
    END IF;

    RAISE EXCEPTION 'Published results cannot be silently overwritten; use an audited revision transaction with app.allow_published_revision = true'
      USING ERRCODE = '42501';
  END IF;

  RETURN NEW;
END;
$$;

CREATE TRIGGER trg_results_guard_published
  BEFORE UPDATE OR DELETE ON public.results
  FOR EACH ROW
  EXECUTE FUNCTION public.guard_published_result_mutation();

-- =============================================================================
-- 3. updated_at Triggers on Mutable Tables
-- =============================================================================

CREATE TRIGGER trg_institutions_updated_at BEFORE UPDATE ON public.institutions FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_profiles_updated_at BEFORE UPDATE ON public.profiles FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_roles_updated_at BEFORE UPDATE ON public.roles FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_permissions_updated_at BEFORE UPDATE ON public.permissions FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_role_permissions_updated_at BEFORE UPDATE ON public.role_permissions FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_user_roles_updated_at BEFORE UPDATE ON public.user_roles FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_auth_tokens_updated_at BEFORE UPDATE ON public.auth_tokens FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_departments_updated_at BEFORE UPDATE ON public.departments FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_programs_updated_at BEFORE UPDATE ON public.programs FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_academic_years_updated_at BEFORE UPDATE ON public.academic_years FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_semesters_updated_at BEFORE UPDATE ON public.semesters FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_batches_updated_at BEFORE UPDATE ON public.batches FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_sections_updated_at BEFORE UPDATE ON public.sections FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_courses_updated_at BEFORE UPDATE ON public.courses FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_course_offerings_updated_at BEFORE UPDATE ON public.course_offerings FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_students_updated_at BEFORE UPDATE ON public.students FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_student_guardians_updated_at BEFORE UPDATE ON public.student_guardians FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_student_academic_history_updated_at BEFORE UPDATE ON public.student_academic_history FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_faculty_updated_at BEFORE UPDATE ON public.faculty FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_enrollments_updated_at BEFORE UPDATE ON public.enrollments FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_exams_updated_at BEFORE UPDATE ON public.exams FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_exam_components_updated_at BEFORE UPDATE ON public.exam_components FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_exam_registrations_updated_at BEFORE UPDATE ON public.exam_registrations FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_marks_import_batches_updated_at BEFORE UPDATE ON public.marks_import_batches FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_marks_staging_records_updated_at BEFORE UPDATE ON public.marks_staging_records FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_marks_updated_at BEFORE UPDATE ON public.marks FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_grade_schemes_updated_at BEFORE UPDATE ON public.grade_schemes FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_grade_bands_updated_at BEFORE UPDATE ON public.grade_bands FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_result_publications_updated_at BEFORE UPDATE ON public.result_publications FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_results_updated_at BEFORE UPDATE ON public.results FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_result_subjects_updated_at BEFORE UPDATE ON public.result_subjects FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_revaluation_requests_updated_at BEFORE UPDATE ON public.revaluation_requests FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_ranking_runs_updated_at BEFORE UPDATE ON public.ranking_runs FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_ranking_entries_updated_at BEFORE UPDATE ON public.ranking_entries FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_file_assets_updated_at BEFORE UPDATE ON public.file_assets FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_async_jobs_updated_at BEFORE UPDATE ON public.async_jobs FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
CREATE TRIGGER trg_notifications_updated_at BEFORE UPDATE ON public.notifications FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- =============================================================================
-- 4. Least-Privilege Schema, Table, Sequence, and Function Grants
-- =============================================================================

GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO anon, authenticated, service_role, campuscore_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO authenticated, service_role, campuscore_app;
GRANT SELECT ON public.roles, public.permissions, public.institutions TO anon;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO anon, authenticated, service_role, campuscore_app;

DO $$
BEGIN
  GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA auth TO anon, authenticated, service_role, campuscore_app;
EXCEPTION
  WHEN insufficient_privilege THEN
    NULL;
END
$$;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO authenticated, service_role;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO authenticated, service_role;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
  GRANT EXECUTE ON FUNCTIONS TO anon, authenticated, service_role;

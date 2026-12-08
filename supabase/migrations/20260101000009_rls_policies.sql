-- 20260101000009_rls_policies.sql
-- Enables and forces PostgreSQL Row Level Security across all 40 public tables,
-- defines SECURITY DEFINER helper functions (preventing policy recursion),
-- grants service_role full policy access, and enforces role, department, faculty,
-- student, guardian, and auditor scoping.

-- =============================================================================
-- 1. SECURITY DEFINER Helper Functions
-- =============================================================================

CREATE OR REPLACE FUNCTION public.current_user_has_role(role_name TEXT)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.user_roles ur
    JOIN public.roles r ON r.id = ur.role_id
    WHERE ur.profile_id = auth.uid()
      AND ur.is_active = true
      AND (r.name = role_name OR r.slug = role_name)
  );
$$;

CREATE OR REPLACE FUNCTION public.current_user_has_permission(perm_code TEXT)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.user_roles ur
    JOIN public.role_permissions rp ON rp.role_id = ur.role_id
    JOIN public.permissions p ON p.id = rp.permission_id
    WHERE ur.profile_id = auth.uid()
      AND ur.is_active = true
      AND p.code = perm_code
  );
$$;

CREATE OR REPLACE FUNCTION public.current_user_hod_department_ids()
RETURNS SETOF UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT DISTINCT dept_id
  FROM (
    SELECT ur.department_id AS dept_id
    FROM public.user_roles ur
    JOIN public.roles r ON r.id = ur.role_id
    WHERE ur.profile_id = auth.uid()
      AND ur.is_active = true
      AND r.name = 'Department HOD'
      AND ur.department_id IS NOT NULL
    UNION
    SELECT d.id AS dept_id
    FROM public.departments d
    WHERE d.hod_profile_id = auth.uid()
      AND d.is_active = true
  ) sub;
$$;

CREATE OR REPLACE FUNCTION public.current_user_faculty_id()
RETURNS UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT f.id
  FROM public.faculty f
  WHERE f.profile_id = auth.uid()
    AND f.is_archived = false
  LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION public.current_user_student_id()
RETURNS UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT s.id
  FROM public.students s
  WHERE s.profile_id = auth.uid()
  LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION public.current_user_guardian_student_ids()
RETURNS SETOF UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT sg.student_id
  FROM public.student_guardians sg
  WHERE sg.guardian_profile_id = auth.uid()
    AND sg.is_verified = true;
$$;

-- Recursion-breaking SECURITY DEFINER scoping helpers
CREATE OR REPLACE FUNCTION public.current_user_faculty_offering_ids()
RETURNS SETOF UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT DISTINCT co.id
  FROM public.course_offerings co
  LEFT JOIN public.exam_components ec ON ec.course_offering_id = co.id
  WHERE co.faculty_id = public.current_user_faculty_id()
     OR ec.assigned_faculty_id = public.current_user_faculty_id();
$$;

CREATE OR REPLACE FUNCTION public.is_student_in_faculty_scope(p_student_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.enrollments e
    WHERE e.student_id = p_student_id
      AND e.course_offering_id IN (SELECT public.current_user_faculty_offering_ids())
  );
$$;

CREATE OR REPLACE FUNCTION public.is_exam_visible_to_student_or_guardian(p_exam_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.exam_registrations er
    WHERE er.exam_id = p_exam_id
      AND (
        er.student_id = public.current_user_student_id()
        OR er.student_id IN (SELECT public.current_user_guardian_student_ids())
      )
  ) OR EXISTS (
    SELECT 1
    FROM public.results r
    WHERE r.exam_id = p_exam_id
      AND r.is_published = true
      AND (
        r.student_id = public.current_user_student_id()
        OR r.student_id IN (SELECT public.current_user_guardian_student_ids())
      )
  );
$$;

CREATE OR REPLACE FUNCTION public.is_component_visible_to_student_or_guardian(p_exam_id UUID, p_offering_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.exam_registrations er
    WHERE er.exam_id = p_exam_id
      AND er.course_offering_id = p_offering_id
      AND (
        er.student_id = public.current_user_student_id()
        OR er.student_id IN (SELECT public.current_user_guardian_student_ids())
      )
  );
$$;

CREATE OR REPLACE FUNCTION public.is_registration_in_faculty_scope(p_reg_id UUID, p_comp_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.exam_registrations er
    JOIN public.course_offerings co ON co.id = er.course_offering_id
    JOIN public.exam_components ec
      ON ec.id = p_comp_id
     AND ec.course_offering_id = er.course_offering_id
     AND ec.exam_id = er.exam_id
    WHERE er.id = p_reg_id
      AND (
        co.faculty_id = public.current_user_faculty_id()
        OR ec.assigned_faculty_id = public.current_user_faculty_id()
      )
  );
$$;

CREATE OR REPLACE FUNCTION public.is_registration_in_hod_dept(p_reg_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.exam_registrations er
    JOIN public.course_offerings co ON co.id = er.course_offering_id
    WHERE er.id = p_reg_id
      AND co.department_id IN (SELECT public.current_user_hod_department_ids())
  );
$$;

CREATE OR REPLACE FUNCTION public.is_result_visible_to_faculty(p_result_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.result_subjects rs
    WHERE rs.result_id = p_result_id
      AND rs.course_offering_id IN (SELECT public.current_user_faculty_offering_ids())
  );
$$;

CREATE OR REPLACE FUNCTION public.is_result_published_for_student_or_guardian(p_result_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.results r
    WHERE r.id = p_result_id
      AND r.is_published = true
      AND (
        r.student_id = public.current_user_student_id()
        OR r.student_id IN (SELECT public.current_user_guardian_student_ids())
      )
  );
$$;

CREATE OR REPLACE FUNCTION public.is_result_in_hod_dept(p_result_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.results r
    WHERE r.id = p_result_id
      AND r.department_id IN (SELECT public.current_user_hod_department_ids())
  );
$$;

CREATE OR REPLACE FUNCTION public.is_student_in_hod_dept(p_student_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.students s
    WHERE s.id = p_student_id
      AND s.department_id IN (SELECT public.current_user_hod_department_ids())
  );
$$;

GRANT EXECUTE ON FUNCTION
  public.current_user_has_role(TEXT),
  public.current_user_has_permission(TEXT),
  public.current_user_hod_department_ids(),
  public.current_user_faculty_id(),
  public.current_user_student_id(),
  public.current_user_guardian_student_ids(),
  public.current_user_faculty_offering_ids(),
  public.is_student_in_faculty_scope(UUID),
  public.is_exam_visible_to_student_or_guardian(UUID),
  public.is_component_visible_to_student_or_guardian(UUID, UUID),
  public.is_registration_in_faculty_scope(UUID, UUID),
  public.is_registration_in_hod_dept(UUID),
  public.is_result_visible_to_faculty(UUID),
  public.is_result_published_for_student_or_guardian(UUID),
  public.is_result_in_hod_dept(UUID),
  public.is_student_in_hod_dept(UUID)
TO anon, authenticated, service_role, campuscore_app;

-- =============================================================================
-- 2. Enable & Force RLS + service_role Full Access on ALL 40 Tables
-- =============================================================================

DO $$
DECLARE
  tbl TEXT;
  all_tables TEXT[] := ARRAY[
    'institutions',
    'profiles',
    'roles',
    'permissions',
    'role_permissions',
    'user_roles',
    'auth_tokens',
    'departments',
    'programs',
    'academic_years',
    'semesters',
    'batches',
    'sections',
    'courses',
    'course_offerings',
    'students',
    'student_guardians',
    'student_academic_history',
    'faculty',
    'enrollments',
    'exams',
    'exam_components',
    'exam_registrations',
    'marks_import_batches',
    'marks_staging_records',
    'marks',
    'marks_change_history',
    'grade_schemes',
    'grade_bands',
    'result_publications',
    'results',
    'result_subjects',
    'result_revisions',
    'revaluation_requests',
    'ranking_runs',
    'ranking_entries',
    'file_assets',
    'async_jobs',
    'audit_logs',
    'notifications'
  ];
BEGIN
  FOREACH tbl IN ARRAY all_tables LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY;', tbl);
    EXECUTE format('ALTER TABLE public.%I FORCE ROW LEVEL SECURITY;', tbl);
    EXECUTE format('CREATE POLICY service_role_all ON public.%I FOR ALL TO service_role USING (true) WITH CHECK (true);', tbl);
  END LOOP;
END
$$;

-- =============================================================================
-- 3. Core Identity & RBAC Policies
-- =============================================================================

-- institutions
CREATE POLICY institutions_select_anon ON public.institutions
  FOR SELECT TO anon USING (is_active = true);

CREATE POLICY institutions_select_auth ON public.institutions
  FOR SELECT TO authenticated USING (true);

CREATE POLICY institutions_admin_manage ON public.institutions
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
  );

-- profiles
CREATE POLICY profiles_select_policy ON public.profiles
  FOR SELECT TO authenticated
  USING (
    id = auth.uid()
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Department HOD')
    OR public.current_user_has_role('Auditor')
  );

CREATE POLICY profiles_update_self ON public.profiles
  FOR UPDATE TO authenticated
  USING (id = auth.uid())
  WITH CHECK (id = auth.uid());

CREATE POLICY profiles_admin_manage ON public.profiles
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
  );

CREATE OR REPLACE FUNCTION public.guard_profiles_sensitive_columns()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = public, auth, pg_temp
AS $$
BEGIN
  IF current_user NOT IN ('postgres', 'service_role', 'supabase_admin')
     AND COALESCE(auth.role(), '') <> 'service_role'
     AND NOT (
       public.current_user_has_role('Super Administrator')
       OR public.current_user_has_role('College Administrator')
     )
  THEN
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.email IS DISTINCT FROM OLD.email
       OR NEW.status IS DISTINCT FROM OLD.status
       OR NEW.email_verified IS DISTINCT FROM OLD.email_verified
       OR NEW.institution_id IS DISTINCT FROM OLD.institution_id
    THEN
      RAISE EXCEPTION 'Insufficient privilege to modify protected profile columns'
        USING ERRCODE = '42501';
    END IF;
  END IF;
  RETURN NEW;
END;
$$;

CREATE TRIGGER trg_profiles_guard_sensitive_columns
  BEFORE UPDATE ON public.profiles
  FOR EACH ROW
  EXECUTE FUNCTION public.guard_profiles_sensitive_columns();

-- roles
CREATE POLICY roles_select_anon ON public.roles FOR SELECT TO anon USING (true);
CREATE POLICY roles_select_auth ON public.roles FOR SELECT TO authenticated USING (true);
CREATE POLICY roles_superadmin_manage ON public.roles
  FOR ALL TO authenticated
  USING (public.current_user_has_role('Super Administrator'))
  WITH CHECK (public.current_user_has_role('Super Administrator'));

-- permissions
CREATE POLICY permissions_select_anon ON public.permissions FOR SELECT TO anon USING (true);
CREATE POLICY permissions_select_auth ON public.permissions FOR SELECT TO authenticated USING (true);
CREATE POLICY permissions_superadmin_manage ON public.permissions
  FOR ALL TO authenticated
  USING (public.current_user_has_role('Super Administrator'))
  WITH CHECK (public.current_user_has_role('Super Administrator'));

-- role_permissions
CREATE POLICY role_permissions_select_auth ON public.role_permissions FOR SELECT TO authenticated USING (true);
CREATE POLICY role_permissions_superadmin_manage ON public.role_permissions
  FOR ALL TO authenticated
  USING (public.current_user_has_role('Super Administrator'))
  WITH CHECK (public.current_user_has_role('Super Administrator'));

-- user_roles (prevent College Administrator from assigning/modifying Super Administrator)
CREATE POLICY user_roles_select ON public.user_roles
  FOR SELECT TO authenticated
  USING (
    profile_id = auth.uid()
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Auditor')
  );

CREATE POLICY user_roles_superadmin_manage ON public.user_roles
  FOR ALL TO authenticated
  USING (public.current_user_has_role('Super Administrator'))
  WITH CHECK (public.current_user_has_role('Super Administrator'));

CREATE POLICY user_roles_college_admin_manage ON public.user_roles
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('College Administrator')
    AND NOT EXISTS (
      SELECT 1 FROM public.roles r
      WHERE r.id = user_roles.role_id AND r.name = 'Super Administrator'
    )
  )
  WITH CHECK (
    public.current_user_has_role('College Administrator')
    AND NOT EXISTS (
      SELECT 1 FROM public.roles r
      WHERE r.id = user_roles.role_id AND r.name = 'Super Administrator'
    )
  );

-- auth_tokens: service_role only (no authenticated/anon policies)

-- =============================================================================
-- 4. Academic Structure Policies
-- =============================================================================

CREATE POLICY departments_select_auth ON public.departments FOR SELECT TO authenticated USING (true);
CREATE POLICY departments_admin_manage ON public.departments
  FOR ALL TO authenticated
  USING (public.current_user_has_role('Super Administrator') OR public.current_user_has_role('College Administrator'))
  WITH CHECK (public.current_user_has_role('Super Administrator') OR public.current_user_has_role('College Administrator'));

CREATE POLICY programs_select_auth ON public.programs FOR SELECT TO authenticated USING (true);
CREATE POLICY programs_admin_manage ON public.programs
  FOR ALL TO authenticated
  USING (public.current_user_has_role('Super Administrator') OR public.current_user_has_role('College Administrator'))
  WITH CHECK (public.current_user_has_role('Super Administrator') OR public.current_user_has_role('College Administrator'));

CREATE POLICY academic_years_select_auth ON public.academic_years FOR SELECT TO authenticated USING (true);
CREATE POLICY academic_years_admin_manage ON public.academic_years
  FOR ALL TO authenticated
  USING (public.current_user_has_role('Super Administrator') OR public.current_user_has_role('College Administrator'))
  WITH CHECK (public.current_user_has_role('Super Administrator') OR public.current_user_has_role('College Administrator'));

CREATE POLICY semesters_select_auth ON public.semesters FOR SELECT TO authenticated USING (true);
CREATE POLICY semesters_admin_manage ON public.semesters
  FOR ALL TO authenticated
  USING (public.current_user_has_role('Super Administrator') OR public.current_user_has_role('College Administrator'))
  WITH CHECK (public.current_user_has_role('Super Administrator') OR public.current_user_has_role('College Administrator'));

CREATE POLICY batches_select_auth ON public.batches FOR SELECT TO authenticated USING (true);
CREATE POLICY batches_admin_manage ON public.batches
  FOR ALL TO authenticated
  USING (public.current_user_has_role('Super Administrator') OR public.current_user_has_role('College Administrator'))
  WITH CHECK (public.current_user_has_role('Super Administrator') OR public.current_user_has_role('College Administrator'));

CREATE POLICY sections_select_auth ON public.sections FOR SELECT TO authenticated USING (true);
CREATE POLICY sections_admin_manage ON public.sections
  FOR ALL TO authenticated
  USING (public.current_user_has_role('Super Administrator') OR public.current_user_has_role('College Administrator'))
  WITH CHECK (public.current_user_has_role('Super Administrator') OR public.current_user_has_role('College Administrator'));

CREATE POLICY courses_select_auth ON public.courses FOR SELECT TO authenticated USING (true);
CREATE POLICY courses_admin_manage ON public.courses
  FOR ALL TO authenticated
  USING (public.current_user_has_role('Super Administrator') OR public.current_user_has_role('College Administrator'))
  WITH CHECK (public.current_user_has_role('Super Administrator') OR public.current_user_has_role('College Administrator'));

CREATE POLICY course_offerings_select_auth ON public.course_offerings FOR SELECT TO authenticated USING (true);
CREATE POLICY course_offerings_admin_manage ON public.course_offerings
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR (public.current_user_has_role('Department HOD') AND department_id IN (SELECT public.current_user_hod_department_ids()))
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR (public.current_user_has_role('Department HOD') AND department_id IN (SELECT public.current_user_hod_department_ids()))
  );

-- =============================================================================
-- 5. Students, Guardians, History, Faculty & Enrollments Policies
-- =============================================================================

-- students
CREATE POLICY students_select_scoped ON public.students
  FOR SELECT TO authenticated
  USING (
    profile_id = auth.uid()
    OR id IN (SELECT public.current_user_guardian_student_ids())
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Auditor')
    OR (
      public.current_user_has_role('Department HOD')
      AND department_id IN (SELECT public.current_user_hod_department_ids())
    )
    OR (
      public.current_user_has_role('Faculty')
      AND public.is_student_in_faculty_scope(students.id)
    )
  );

CREATE POLICY students_admin_manage ON public.students
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
  );

CREATE POLICY students_hod_manage ON public.students
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Department HOD')
    AND department_id IN (SELECT public.current_user_hod_department_ids())
  )
  WITH CHECK (
    public.current_user_has_role('Department HOD')
    AND department_id IN (SELECT public.current_user_hod_department_ids())
  );

-- student_guardians
CREATE POLICY student_guardians_select_scoped ON public.student_guardians
  FOR SELECT TO authenticated
  USING (
    guardian_profile_id = auth.uid()
    OR student_id = public.current_user_student_id()
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Auditor')
    OR (
      public.current_user_has_role('Department HOD')
      AND public.is_student_in_hod_dept(student_guardians.student_id)
    )
  );

CREATE POLICY student_guardians_admin_manage ON public.student_guardians
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
  );

-- student_academic_history
CREATE POLICY student_academic_history_select_scoped ON public.student_academic_history
  FOR SELECT TO authenticated
  USING (
    student_id = public.current_user_student_id()
    OR student_id IN (SELECT public.current_user_guardian_student_ids())
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Auditor')
    OR (
      public.current_user_has_role('Department HOD')
      AND public.is_student_in_hod_dept(student_academic_history.student_id)
    )
  );

CREATE POLICY student_academic_history_manage ON public.student_academic_history
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR (
      public.current_user_has_role('Department HOD')
      AND public.is_student_in_hod_dept(student_academic_history.student_id)
    )
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR (
      public.current_user_has_role('Department HOD')
      AND public.is_student_in_hod_dept(student_academic_history.student_id)
    )
  );

-- faculty
CREATE POLICY faculty_select_scoped ON public.faculty
  FOR SELECT TO authenticated
  USING (
    profile_id = auth.uid()
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Department HOD')
    OR public.current_user_has_role('Faculty')
    OR public.current_user_has_role('Auditor')
  );

CREATE POLICY faculty_admin_manage ON public.faculty
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR (
      public.current_user_has_role('Department HOD')
      AND department_id IN (SELECT public.current_user_hod_department_ids())
    )
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR (
      public.current_user_has_role('Department HOD')
      AND department_id IN (SELECT public.current_user_hod_department_ids())
    )
  );

-- enrollments
CREATE POLICY enrollments_select_scoped ON public.enrollments
  FOR SELECT TO authenticated
  USING (
    student_id = public.current_user_student_id()
    OR student_id IN (SELECT public.current_user_guardian_student_ids())
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Auditor')
    OR (
      public.current_user_has_role('Department HOD')
      AND EXISTS (
        SELECT 1 FROM public.course_offerings co
        WHERE co.id = enrollments.course_offering_id
          AND co.department_id IN (SELECT public.current_user_hod_department_ids())
      )
    )
    OR (
      public.current_user_has_role('Faculty')
      AND course_offering_id IN (SELECT public.current_user_faculty_offering_ids())
    )
  );

CREATE POLICY enrollments_manage ON public.enrollments
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR (
      public.current_user_has_role('Department HOD')
      AND EXISTS (
        SELECT 1 FROM public.course_offerings co
        WHERE co.id = enrollments.course_offering_id
          AND co.department_id IN (SELECT public.current_user_hod_department_ids())
      )
    )
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR (
      public.current_user_has_role('Department HOD')
      AND EXISTS (
        SELECT 1 FROM public.course_offerings co
        WHERE co.id = enrollments.course_offering_id
          AND co.department_id IN (SELECT public.current_user_hod_department_ids())
      )
    )
  );

-- =============================================================================
-- 6. Examinations & Marks Policies
-- =============================================================================

-- exams
CREATE POLICY exams_select_scoped ON public.exams
  FOR SELECT TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Department HOD')
    OR public.current_user_has_role('Faculty')
    OR public.current_user_has_role('Auditor')
    OR public.is_exam_visible_to_student_or_guardian(exams.id)
  );

CREATE POLICY exams_manage ON public.exams
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  );

-- exam_components
CREATE POLICY exam_components_select_scoped ON public.exam_components
  FOR SELECT TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Department HOD')
    OR public.current_user_has_role('Faculty')
    OR public.current_user_has_role('Auditor')
    OR public.is_component_visible_to_student_or_guardian(exam_components.exam_id, exam_components.course_offering_id)
  );

CREATE POLICY exam_components_manage ON public.exam_components
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  );

-- exam_registrations
CREATE POLICY exam_registrations_select_scoped ON public.exam_registrations
  FOR SELECT TO authenticated
  USING (
    student_id = public.current_user_student_id()
    OR student_id IN (SELECT public.current_user_guardian_student_ids())
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Auditor')
    OR (
      public.current_user_has_role('Department HOD')
      AND EXISTS (
        SELECT 1 FROM public.course_offerings co
        WHERE co.id = exam_registrations.course_offering_id
          AND co.department_id IN (SELECT public.current_user_hod_department_ids())
      )
    )
    OR (
      public.current_user_has_role('Faculty')
      AND course_offering_id IN (SELECT public.current_user_faculty_offering_ids())
    )
  );

CREATE POLICY exam_registrations_manage ON public.exam_registrations
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  );

-- marks_import_batches
CREATE POLICY marks_import_batches_select_scoped ON public.marks_import_batches
  FOR SELECT TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Auditor')
    OR (
      public.current_user_has_role('Department HOD')
      AND EXISTS (
        SELECT 1 FROM public.course_offerings co
        WHERE co.id = marks_import_batches.course_offering_id
          AND co.department_id IN (SELECT public.current_user_hod_department_ids())
      )
    )
    OR (
      public.current_user_has_role('Faculty')
      AND course_offering_id IN (SELECT public.current_user_faculty_offering_ids())
    )
  );

CREATE POLICY marks_import_batches_manage ON public.marks_import_batches
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR (
      public.current_user_has_role('Faculty')
      AND uploaded_by = auth.uid()
      AND course_offering_id IN (SELECT public.current_user_faculty_offering_ids())
    )
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR (
      public.current_user_has_role('Faculty')
      AND uploaded_by = auth.uid()
      AND course_offering_id IN (SELECT public.current_user_faculty_offering_ids())
    )
  );

-- marks_staging_records
CREATE POLICY marks_staging_records_select_scoped ON public.marks_staging_records
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.marks_import_batches b
      WHERE b.id = marks_staging_records.batch_id
        AND (
          public.current_user_has_role('Super Administrator')
          OR public.current_user_has_role('College Administrator')
          OR public.current_user_has_role('Examination Controller')
          OR public.current_user_has_role('Auditor')
          OR (
            public.current_user_has_role('Department HOD')
            AND EXISTS (
              SELECT 1 FROM public.course_offerings co
              WHERE co.id = b.course_offering_id
                AND co.department_id IN (SELECT public.current_user_hod_department_ids())
            )
          )
          OR (
            public.current_user_has_role('Faculty')
            AND b.course_offering_id IN (SELECT public.current_user_faculty_offering_ids())
          )
        )
    )
  );

CREATE POLICY marks_staging_records_manage ON public.marks_staging_records
  FOR ALL TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.marks_import_batches b
      WHERE b.id = marks_staging_records.batch_id
        AND (
          public.current_user_has_role('Super Administrator')
          OR public.current_user_has_role('College Administrator')
          OR public.current_user_has_role('Examination Controller')
          OR (
            public.current_user_has_role('Faculty')
            AND b.uploaded_by = auth.uid()
            AND b.course_offering_id IN (SELECT public.current_user_faculty_offering_ids())
          )
        )
    )
  )
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.marks_import_batches b
      WHERE b.id = marks_staging_records.batch_id
        AND (
          public.current_user_has_role('Super Administrator')
          OR public.current_user_has_role('College Administrator')
          OR public.current_user_has_role('Examination Controller')
          OR (
            public.current_user_has_role('Faculty')
            AND b.uploaded_by = auth.uid()
            AND b.course_offering_id IN (SELECT public.current_user_faculty_offering_ids())
          )
        )
    )
  );

-- marks (ZERO Student/Guardian SELECT; strict Faculty/HOD transition WITH CHECK clauses)
CREATE POLICY marks_select_admin_controller_auditor ON public.marks
  FOR SELECT TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Auditor')
  );

CREATE POLICY marks_select_hod ON public.marks
  FOR SELECT TO authenticated
  USING (
    public.current_user_has_role('Department HOD')
    AND public.is_registration_in_hod_dept(marks.exam_registration_id)
  );

CREATE POLICY marks_select_faculty ON public.marks
  FOR SELECT TO authenticated
  USING (
    public.current_user_has_role('Faculty')
    AND public.is_registration_in_faculty_scope(marks.exam_registration_id, marks.exam_component_id)
  );

CREATE POLICY marks_insert_faculty ON public.marks
  FOR INSERT TO authenticated
  WITH CHECK (
    public.current_user_has_role('Faculty')
    AND workflow_status = 'DRAFT'
    AND public.is_registration_in_faculty_scope(marks.exam_registration_id, marks.exam_component_id)
  );

CREATE POLICY marks_update_faculty ON public.marks
  FOR UPDATE TO authenticated
  USING (
    public.current_user_has_role('Faculty')
    AND workflow_status = 'DRAFT'
    AND public.is_registration_in_faculty_scope(marks.exam_registration_id, marks.exam_component_id)
  )
  WITH CHECK (
    public.current_user_has_role('Faculty')
    AND workflow_status IN ('DRAFT', 'SUBMITTED')
    AND public.is_registration_in_faculty_scope(marks.exam_registration_id, marks.exam_component_id)
  );

CREATE POLICY marks_update_hod ON public.marks
  FOR UPDATE TO authenticated
  USING (
    public.current_user_has_role('Department HOD')
    AND workflow_status = 'SUBMITTED'
    AND public.is_registration_in_hod_dept(marks.exam_registration_id)
  )
  WITH CHECK (
    public.current_user_has_role('Department HOD')
    AND workflow_status IN ('SUBMITTED', 'VERIFIED')
    AND public.is_registration_in_hod_dept(marks.exam_registration_id)
  );

CREATE POLICY marks_manage_controller_admin ON public.marks
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  );

-- marks_change_history (ZERO Student/Guardian SELECT)
CREATE POLICY marks_change_history_select_scoped ON public.marks_change_history
  FOR SELECT TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Auditor')
    OR (
      public.current_user_has_role('Department HOD')
      AND public.is_registration_in_hod_dept(marks_change_history.exam_registration_id)
    )
    OR (
      public.current_user_has_role('Faculty')
      AND public.is_registration_in_faculty_scope(marks_change_history.exam_registration_id, marks_change_history.exam_component_id)
    )
  );

CREATE POLICY marks_change_history_insert_scoped ON public.marks_change_history
  FOR INSERT TO authenticated
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR (
      public.current_user_has_role('Department HOD')
      AND public.is_registration_in_hod_dept(marks_change_history.exam_registration_id)
    )
    OR (
      public.current_user_has_role('Faculty')
      AND public.is_registration_in_faculty_scope(marks_change_history.exam_registration_id, marks_change_history.exam_component_id)
    )
  );

-- =============================================================================
-- 7. Grading, Results, Publications & Revisions Policies
-- =============================================================================

CREATE POLICY grade_schemes_select_auth ON public.grade_schemes FOR SELECT TO authenticated USING (true);
CREATE POLICY grade_schemes_manage ON public.grade_schemes
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  );

CREATE POLICY grade_bands_select_auth ON public.grade_bands FOR SELECT TO authenticated USING (true);
CREATE POLICY grade_bands_manage ON public.grade_bands
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  );

-- result_publications
CREATE POLICY result_publications_select_scoped ON public.result_publications
  FOR SELECT TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Department HOD')
    OR public.current_user_has_role('Faculty')
    OR public.current_user_has_role('Auditor')
    OR lifecycle_status IN ('PUBLISHED', 'ARCHIVED')
  );

CREATE POLICY result_publications_manage ON public.result_publications
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  );

-- results
CREATE POLICY results_select_scoped ON public.results
  FOR SELECT TO authenticated
  USING (
    (student_id = public.current_user_student_id() AND is_published = true)
    OR (student_id IN (SELECT public.current_user_guardian_student_ids()) AND is_published = true)
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Auditor')
    OR (
      public.current_user_has_role('Department HOD')
      AND department_id IN (SELECT public.current_user_hod_department_ids())
    )
    OR (
      public.current_user_has_role('Faculty')
      AND public.is_result_visible_to_faculty(results.id)
    )
  );

CREATE POLICY results_manage ON public.results
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  );

-- result_subjects
CREATE POLICY result_subjects_select_scoped ON public.result_subjects
  FOR SELECT TO authenticated
  USING (
    public.is_result_published_for_student_or_guardian(result_subjects.result_id)
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Auditor')
    OR (
      public.current_user_has_role('Department HOD')
      AND public.is_result_in_hod_dept(result_subjects.result_id)
    )
    OR (
      public.current_user_has_role('Faculty')
      AND course_offering_id IN (SELECT public.current_user_faculty_offering_ids())
    )
  );

CREATE POLICY result_subjects_manage ON public.result_subjects
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  );

-- result_revisions
CREATE POLICY result_revisions_select_scoped ON public.result_revisions
  FOR SELECT TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Auditor')
    OR (
      public.current_user_has_role('Department HOD')
      AND public.is_result_in_hod_dept(result_revisions.result_id)
    )
  );

CREATE POLICY result_revisions_insert_authorized ON public.result_revisions
  FOR INSERT TO authenticated
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  );

-- =============================================================================
-- 8. Revaluation, Rankings, Files, Async Jobs, Audit & Notifications Policies
-- =============================================================================

-- revaluation_requests
CREATE POLICY revaluation_requests_select_scoped ON public.revaluation_requests
  FOR SELECT TO authenticated
  USING (
    student_id = public.current_user_student_id()
    OR student_id IN (SELECT public.current_user_guardian_student_ids())
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Auditor')
    OR (
      public.current_user_has_role('Department HOD')
      AND public.is_result_in_hod_dept(revaluation_requests.result_id)
    )
  );

CREATE POLICY revaluation_requests_insert_student ON public.revaluation_requests
  FOR INSERT TO authenticated
  WITH CHECK (
    (
      student_id = public.current_user_student_id()
      AND requested_by = auth.uid()
      AND status = 'PENDING'
      AND public.is_result_published_for_student_or_guardian(revaluation_requests.result_id)
    )
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  );

CREATE POLICY revaluation_requests_manage_reviewers ON public.revaluation_requests
  FOR UPDATE TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR (
      public.current_user_has_role('Department HOD')
      AND public.is_result_in_hod_dept(revaluation_requests.result_id)
    )
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR (
      public.current_user_has_role('Department HOD')
      AND public.is_result_in_hod_dept(revaluation_requests.result_id)
    )
  );

-- ranking_runs
CREATE POLICY ranking_runs_select_scoped ON public.ranking_runs
  FOR SELECT TO authenticated
  USING (
    (is_official = true AND is_preview = false)
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Auditor')
    OR (
      public.current_user_has_role('Department HOD')
      AND (
        is_official = true
        OR (scope_type = 'DEPARTMENT' AND scope_id IN (SELECT public.current_user_hod_department_ids()))
      )
    )
  );

CREATE POLICY ranking_runs_manage ON public.ranking_runs
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR (
      public.current_user_has_role('Department HOD')
      AND is_preview = true
      AND is_official = false
      AND scope_type = 'DEPARTMENT'
      AND scope_id IN (SELECT public.current_user_hod_department_ids())
    )
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR (
      public.current_user_has_role('Department HOD')
      AND is_preview = true
      AND is_official = false
      AND scope_type = 'DEPARTMENT'
      AND scope_id IN (SELECT public.current_user_hod_department_ids())
    )
  );

-- ranking_entries
CREATE POLICY ranking_entries_select_scoped ON public.ranking_entries
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.ranking_runs rr
      WHERE rr.id = ranking_entries.ranking_run_id
        AND (
          (rr.is_official = true AND rr.is_preview = false)
          OR public.current_user_has_role('Super Administrator')
          OR public.current_user_has_role('College Administrator')
          OR public.current_user_has_role('Examination Controller')
          OR public.current_user_has_role('Auditor')
          OR (
            public.current_user_has_role('Department HOD')
            AND (
              rr.is_official = true
              OR (rr.scope_type = 'DEPARTMENT' AND rr.scope_id IN (SELECT public.current_user_hod_department_ids()))
            )
          )
        )
    )
  );

CREATE POLICY ranking_entries_manage ON public.ranking_entries
  FOR ALL TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR (
      public.current_user_has_role('Department HOD')
      AND EXISTS (
        SELECT 1 FROM public.ranking_runs rr
        WHERE rr.id = ranking_entries.ranking_run_id
          AND rr.is_preview = true
          AND rr.is_official = false
          AND rr.scope_type = 'DEPARTMENT'
          AND rr.scope_id IN (SELECT public.current_user_hod_department_ids())
      )
    )
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR (
      public.current_user_has_role('Department HOD')
      AND EXISTS (
        SELECT 1 FROM public.ranking_runs rr
        WHERE rr.id = ranking_entries.ranking_run_id
          AND rr.is_preview = true
          AND rr.is_official = false
          AND rr.scope_type = 'DEPARTMENT'
          AND rr.scope_id IN (SELECT public.current_user_hod_department_ids())
      )
    )
  );

-- file_assets
CREATE POLICY file_assets_select_scoped ON public.file_assets
  FOR SELECT TO authenticated
  USING (
    owner_profile_id = auth.uid()
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR public.current_user_has_role('Auditor')
    OR (
      public.current_user_has_role('Department HOD')
      AND (
        owner_profile_id = auth.uid()
        OR visibility = 'INSTITUTION'
        OR (
          entity_type = 'STUDENT'
          AND entity_id IS NOT NULL
          AND public.is_student_in_hod_dept(entity_id)
        )
      )
    )
    OR (
      entity_type = 'STUDENT'
      AND (
        entity_id = public.current_user_student_id()
        OR entity_id IN (SELECT public.current_user_guardian_student_ids())
      )
    )
    OR (
      entity_type = 'RESULT'
      AND public.is_result_published_for_student_or_guardian(file_assets.entity_id)
    )
    OR (
      visibility = 'INSTITUTION'
      AND bucket = 'reports'
      AND entity_type IN ('MERIT_LIST', 'EXAM_STATISTICS')
    )
  );

CREATE POLICY file_assets_insert_auth ON public.file_assets
  FOR INSERT TO authenticated
  WITH CHECK (
    owner_profile_id = auth.uid()
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR (
      public.current_user_has_role('Department HOD')
      AND entity_type = 'STUDENT'
      AND entity_id IS NOT NULL
      AND public.is_student_in_hod_dept(entity_id)
    )
  );

CREATE POLICY file_assets_manage_owner_or_admin ON public.file_assets
  FOR UPDATE TO authenticated
  USING (
    owner_profile_id = auth.uid()
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR (
      public.current_user_has_role('Department HOD')
      AND entity_type = 'STUDENT'
      AND entity_id IS NOT NULL
      AND public.is_student_in_hod_dept(entity_id)
    )
  )
  WITH CHECK (
    owner_profile_id = auth.uid()
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR (
      public.current_user_has_role('Department HOD')
      AND entity_type = 'STUDENT'
      AND entity_id IS NOT NULL
      AND public.is_student_in_hod_dept(entity_id)
    )
  );

CREATE POLICY file_assets_delete_admin ON public.file_assets
  FOR DELETE TO authenticated
  USING (
    owner_profile_id = auth.uid()
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  );

-- async_jobs
CREATE POLICY async_jobs_select_scoped ON public.async_jobs
  FOR SELECT TO authenticated
  USING (
    requested_by = auth.uid()
    OR public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
    OR (
      public.current_user_has_role('Department HOD')
      AND (payload ? 'department_id')
      AND (payload ->> 'department_id') ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
      AND (payload ->> 'department_id')::uuid IN (SELECT public.current_user_hod_department_ids())
    )
  );

CREATE POLICY async_jobs_insert_owner ON public.async_jobs
  FOR INSERT TO authenticated
  WITH CHECK (requested_by = auth.uid());

CREATE POLICY async_jobs_update_admin_controller ON public.async_jobs
  FOR UPDATE TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  )
  WITH CHECK (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Examination Controller')
  );

-- audit_logs (SELECT for admins & auditor; INSERT allowed; no UPDATE/DELETE policies)
CREATE POLICY audit_logs_select_authorized ON public.audit_logs
  FOR SELECT TO authenticated
  USING (
    public.current_user_has_role('Super Administrator')
    OR public.current_user_has_role('College Administrator')
    OR public.current_user_has_role('Auditor')
  );

CREATE POLICY audit_logs_insert_auth ON public.audit_logs
  FOR INSERT TO authenticated
  WITH CHECK (actor_profile_id = auth.uid() OR actor_profile_id IS NULL);

-- notifications (strictly recipient_profile_id = auth.uid())
CREATE POLICY notifications_select_self ON public.notifications
  FOR SELECT TO authenticated
  USING (recipient_profile_id = auth.uid());

CREATE POLICY notifications_update_self ON public.notifications
  FOR UPDATE TO authenticated
  USING (recipient_profile_id = auth.uid())
  WITH CHECK (recipient_profile_id = auth.uid());

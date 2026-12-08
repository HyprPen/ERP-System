-- 20260101000006_grading_results_revisions.sql
-- Configurable grade schemes, grade bands, result publications, results, result subjects, and immutable revisions.

-- 28. grade_schemes
CREATE TABLE public.grade_schemes (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  institution_id UUID NOT NULL REFERENCES public.institutions(id) ON DELETE CASCADE,
  program_id UUID REFERENCES public.programs(id) ON DELETE SET NULL,
  academic_year_id UUID REFERENCES public.academic_years(id) ON DELETE SET NULL,
  name TEXT NOT NULL,
  code TEXT NOT NULL,
  version INT NOT NULL DEFAULT 1 CHECK (version >= 1),
  rounding_scale INT NOT NULL DEFAULT 2 CHECK (rounding_scale >= 0 AND rounding_scale <= 6),
  rounding_mode TEXT NOT NULL DEFAULT 'ROUND_HALF_UP' CHECK (rounding_mode IN ('ROUND_HALF_UP')),
  pass_percentage NUMERIC(5,2) NOT NULL DEFAULT 40.00 CHECK (pass_percentage >= 0 AND pass_percentage <= 100),
  is_default BOOLEAN NOT NULL DEFAULT false,
  is_active BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE NULLS NOT DISTINCT (institution_id, program_id, academic_year_id, code, version)
);

ALTER TABLE public.course_offerings
  ADD CONSTRAINT fk_course_offerings_grade_scheme
  FOREIGN KEY (grade_scheme_id) REFERENCES public.grade_schemes(id) ON DELETE SET NULL;

-- 29. grade_bands
CREATE TABLE public.grade_bands (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  grade_scheme_id UUID NOT NULL REFERENCES public.grade_schemes(id) ON DELETE CASCADE,
  min_percentage NUMERIC(5,2) NOT NULL,
  max_percentage NUMERIC(5,2) NOT NULL,
  grade_letter TEXT NOT NULL,
  grade_point NUMERIC(4,2) NOT NULL CHECK (grade_point >= 0),
  is_pass BOOLEAN NOT NULL,
  remarks TEXT,
  display_order INT NOT NULL DEFAULT 1,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (min_percentage >= 0 AND max_percentage <= 100 AND min_percentage <= max_percentage),
  UNIQUE (grade_scheme_id, grade_letter)
);

-- 30. result_publications
CREATE TABLE public.result_publications (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  institution_id UUID NOT NULL REFERENCES public.institutions(id) ON DELETE CASCADE,
  exam_id UUID NOT NULL REFERENCES public.exams(id) ON DELETE CASCADE,
  academic_year_id UUID NOT NULL REFERENCES public.academic_years(id) ON DELETE RESTRICT,
  semester_id UUID NOT NULL REFERENCES public.semesters(id) ON DELETE RESTRICT,
  department_id UUID REFERENCES public.departments(id) ON DELETE SET NULL,
  program_id UUID REFERENCES public.programs(id) ON DELETE SET NULL,
  title TEXT NOT NULL,
  lifecycle_status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (lifecycle_status IN ('DRAFT', 'SUBMITTED', 'VERIFIED', 'CALCULATED', 'APPROVED', 'PUBLISHED', 'ARCHIVED')),
  scheduled_publish_at TIMESTAMPTZ,
  published_at TIMESTAMPTZ,
  approved_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
  published_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
  notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 31. results
CREATE TABLE public.results (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  institution_id UUID NOT NULL REFERENCES public.institutions(id) ON DELETE CASCADE,
  student_id UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  exam_id UUID NOT NULL REFERENCES public.exams(id) ON DELETE CASCADE,
  academic_year_id UUID NOT NULL REFERENCES public.academic_years(id) ON DELETE RESTRICT,
  semester_id UUID NOT NULL REFERENCES public.semesters(id) ON DELETE RESTRICT,
  department_id UUID NOT NULL REFERENCES public.departments(id) ON DELETE RESTRICT,
  program_id UUID NOT NULL REFERENCES public.programs(id) ON DELETE RESTRICT,
  batch_id UUID NOT NULL REFERENCES public.batches(id) ON DELETE RESTRICT,
  section_id UUID REFERENCES public.sections(id) ON DELETE SET NULL,
  publication_id UUID REFERENCES public.result_publications(id) ON DELETE SET NULL,
  total_marks_obtained NUMERIC(9,2) NOT NULL DEFAULT 0.00,
  max_total_marks NUMERIC(9,2) NOT NULL DEFAULT 0.00,
  percentage NUMERIC(6,2) NOT NULL DEFAULT 0.00,
  sgpa NUMERIC(4,2) NOT NULL DEFAULT 0.00,
  cgpa NUMERIC(4,2) NOT NULL DEFAULT 0.00,
  credits_attempted NUMERIC(6,2) NOT NULL DEFAULT 0.00,
  credits_earned NUMERIC(6,2) NOT NULL DEFAULT 0.00,
  backlog_count INT NOT NULL DEFAULT 0 CHECK (backlog_count >= 0),
  result_status TEXT NOT NULL CHECK (result_status IN ('PASS', 'FAIL', 'ABSENT', 'WITHHELD', 'INCOMPLETE', 'MALPRACTICE')),
  lifecycle_status TEXT NOT NULL DEFAULT 'CALCULATED' CHECK (lifecycle_status IN ('DRAFT', 'SUBMITTED', 'VERIFIED', 'CALCULATED', 'APPROVED', 'PUBLISHED', 'ARCHIVED')),
  is_published BOOLEAN NOT NULL DEFAULT false,
  published_at TIMESTAMPTZ,
  calculation_version TEXT NOT NULL DEFAULT '1.0.0',
  grading_scheme_id UUID REFERENCES public.grade_schemes(id) ON DELETE SET NULL,
  grading_scheme_version INT NOT NULL DEFAULT 1,
  calculated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  academic_context JSONB NOT NULL DEFAULT '{}'::jsonb,
  current_revision_no INT NOT NULL DEFAULT 1 CHECK (current_revision_no >= 1),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (student_id, exam_id)
);

-- 32. result_subjects
CREATE TABLE public.result_subjects (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  result_id UUID NOT NULL REFERENCES public.results(id) ON DELETE CASCADE,
  course_offering_id UUID NOT NULL REFERENCES public.course_offerings(id) ON DELETE RESTRICT,
  course_id UUID NOT NULL REFERENCES public.courses(id) ON DELETE RESTRICT,
  exam_registration_id UUID NOT NULL REFERENCES public.exam_registrations(id) ON DELETE RESTRICT,
  raw_marks_obtained NUMERIC(7,2) NOT NULL DEFAULT 0.00,
  raw_max_marks NUMERIC(7,2) NOT NULL DEFAULT 0.00,
  weighted_percentage NUMERIC(6,2) NOT NULL DEFAULT 0.00,
  grade_letter TEXT NOT NULL,
  grade_point NUMERIC(4,2) NOT NULL DEFAULT 0.00,
  credits NUMERIC(4,2) NOT NULL DEFAULT 0.00,
  credits_earned NUMERIC(4,2) NOT NULL DEFAULT 0.00,
  component_breakdown JSONB NOT NULL DEFAULT '[]'::jsonb,
  subject_status TEXT NOT NULL CHECK (subject_status IN ('PASS', 'FAIL', 'ABSENT', 'WITHHELD', 'INCOMPLETE', 'MALPRACTICE')),
  is_backlog BOOLEAN NOT NULL DEFAULT false,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (result_id, course_offering_id)
);

-- 33. result_revisions (immutable; revaluation_request_id FK added in 0007)
CREATE TABLE public.result_revisions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  result_id UUID NOT NULL REFERENCES public.results(id) ON DELETE RESTRICT,
  revision_no INT NOT NULL CHECK (revision_no >= 1),
  previous_snapshot JSONB NOT NULL,
  new_snapshot JSONB NOT NULL,
  reason TEXT NOT NULL,
  revaluation_request_id UUID,
  changed_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
  changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (result_id, revision_no)
);

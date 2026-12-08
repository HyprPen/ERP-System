-- 20260101000005_exams_and_marks.sql
-- Examinations, configurable exam components, registrations, marks staging/import, marks, and immutable change history.

-- 21. exams
CREATE TABLE public.exams (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  institution_id UUID NOT NULL REFERENCES public.institutions(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  exam_code TEXT NOT NULL,
  exam_type TEXT NOT NULL CHECK (exam_type IN ('REGULAR', 'MID_SEM', 'END_SEM', 'SUPPLEMENTARY', 'SPECIAL')),
  academic_year_id UUID NOT NULL REFERENCES public.academic_years(id) ON DELETE RESTRICT,
  semester_id UUID NOT NULL REFERENCES public.semesters(id) ON DELETE RESTRICT,
  department_id UUID REFERENCES public.departments(id) ON DELETE SET NULL,
  program_id UUID REFERENCES public.programs(id) ON DELETE SET NULL,
  course_offering_id UUID REFERENCES public.course_offerings(id) ON DELETE SET NULL,
  marks_entry_deadline TIMESTAMPTZ,
  eligibility_min_attendance_pct NUMERIC(5,2) NOT NULL DEFAULT 0.00 CHECK (eligibility_min_attendance_pct >= 0 AND eligibility_min_attendance_pct <= 100),
  status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT', 'SCHEDULED', 'ONGOING', 'MARKS_ENTRY', 'VERIFICATION', 'COMPLETED', 'ARCHIVED')),
  created_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (institution_id, exam_code)
);

-- 22. exam_components
CREATE TABLE public.exam_components (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  exam_id UUID NOT NULL REFERENCES public.exams(id) ON DELETE CASCADE,
  course_offering_id UUID NOT NULL REFERENCES public.course_offerings(id) ON DELETE CASCADE,
  component_type TEXT NOT NULL CHECK (component_type IN ('INTERNAL_ASSESSMENT', 'MID_SEMESTER', 'END_SEMESTER', 'PRACTICAL', 'LABORATORY', 'VIVA', 'PROJECT')),
  name TEXT NOT NULL,
  max_marks NUMERIC(7,2) NOT NULL CHECK (max_marks > 0),
  passing_marks NUMERIC(7,2) NOT NULL DEFAULT 0.00 CHECK (passing_marks >= 0 AND passing_marks <= max_marks),
  weight_percentage NUMERIC(5,2) NOT NULL DEFAULT 0.00 CHECK (weight_percentage >= 0 AND weight_percentage <= 100),
  is_mandatory_to_pass BOOLEAN NOT NULL DEFAULT true,
  assigned_faculty_id UUID REFERENCES public.faculty(id) ON DELETE SET NULL,
  display_order INT NOT NULL DEFAULT 1,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (exam_id, course_offering_id, component_type, name)
);

-- 23. exam_registrations
CREATE TABLE public.exam_registrations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  exam_id UUID NOT NULL REFERENCES public.exams(id) ON DELETE CASCADE,
  student_id UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  course_offering_id UUID NOT NULL REFERENCES public.course_offerings(id) ON DELETE CASCADE,
  hall_ticket_number TEXT,
  is_eligible BOOLEAN NOT NULL DEFAULT true,
  ineligibility_reason TEXT,
  registration_status TEXT NOT NULL DEFAULT 'REGISTERED' CHECK (registration_status IN ('REGISTERED', 'DEBARRED', 'ABSENT', 'MALPRACTICE', 'WITHHELD')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (exam_id, student_id, course_offering_id)
);

-- 24. marks_import_batches
CREATE TABLE public.marks_import_batches (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  exam_id UUID NOT NULL REFERENCES public.exams(id) ON DELETE CASCADE,
  course_offering_id UUID NOT NULL REFERENCES public.course_offerings(id) ON DELETE CASCADE,
  exam_component_id UUID REFERENCES public.exam_components(id) ON DELETE SET NULL,
  file_asset_id UUID,
  uploaded_by UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
  column_mapping JSONB NOT NULL DEFAULT '{}'::jsonb,
  status TEXT NOT NULL DEFAULT 'UPLOADED' CHECK (status IN ('UPLOADED', 'STAGED', 'VALIDATED', 'COMMITTED', 'FAILED', 'CANCELLED')),
  total_rows INT NOT NULL DEFAULT 0 CHECK (total_rows >= 0),
  valid_rows INT NOT NULL DEFAULT 0 CHECK (valid_rows >= 0),
  error_rows INT NOT NULL DEFAULT 0 CHECK (error_rows >= 0),
  validation_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
  committed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 25. marks_staging_records
CREATE TABLE public.marks_staging_records (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  batch_id UUID NOT NULL REFERENCES public.marks_import_batches(id) ON DELETE CASCADE,
  row_number INT NOT NULL CHECK (row_number >= 1),
  raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  resolved_student_id UUID REFERENCES public.students(id) ON DELETE SET NULL,
  resolved_registration_id UUID REFERENCES public.exam_registrations(id) ON DELETE SET NULL,
  resolved_component_id UUID REFERENCES public.exam_components(id) ON DELETE SET NULL,
  parsed_marks NUMERIC(7,2),
  is_absent BOOLEAN NOT NULL DEFAULT false,
  validation_status TEXT NOT NULL DEFAULT 'VALID' CHECK (validation_status IN ('VALID', 'ERROR')),
  validation_errors JSONB NOT NULL DEFAULT '[]'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 26. marks
CREATE TABLE public.marks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  exam_registration_id UUID NOT NULL REFERENCES public.exam_registrations(id) ON DELETE CASCADE,
  exam_component_id UUID NOT NULL REFERENCES public.exam_components(id) ON DELETE CASCADE,
  marks_obtained NUMERIC(7,2),
  is_absent BOOLEAN NOT NULL DEFAULT false,
  remarks TEXT,
  workflow_status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (workflow_status IN ('DRAFT', 'SUBMITTED', 'VERIFIED', 'LOCKED')),
  entered_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
  submitted_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
  submitted_at TIMESTAMPTZ,
  verified_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
  verified_at TIMESTAMPTZ,
  locked_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
  locked_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (exam_registration_id, exam_component_id),
  CHECK (marks_obtained IS NULL OR marks_obtained >= 0),
  CHECK ((is_absent = true AND marks_obtained IS NULL) OR (is_absent = false))
);

-- 27. marks_change_history (immutable append-only)
CREATE TABLE public.marks_change_history (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  mark_id UUID NOT NULL REFERENCES public.marks(id) ON DELETE RESTRICT,
  exam_registration_id UUID NOT NULL,
  exam_component_id UUID NOT NULL,
  action TEXT NOT NULL CHECK (action IN ('CREATE', 'UPDATE', 'SUBMIT', 'VERIFY', 'LOCK', 'UNLOCK', 'CORRECT')),
  old_marks NUMERIC(7,2),
  new_marks NUMERIC(7,2),
  old_is_absent BOOLEAN,
  new_is_absent BOOLEAN,
  old_status TEXT,
  new_status TEXT,
  reason TEXT,
  changed_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
  changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

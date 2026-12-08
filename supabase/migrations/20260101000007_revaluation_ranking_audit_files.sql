-- 20260101000007_revaluation_ranking_audit_files.sql
-- Revaluation requests, ranking runs/entries, file assets, async jobs, audit logs, notifications, and deferred FKs.

-- 34. revaluation_requests
CREATE TABLE public.revaluation_requests (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  result_id UUID NOT NULL REFERENCES public.results(id) ON DELETE CASCADE,
  result_subject_id UUID REFERENCES public.result_subjects(id) ON DELETE CASCADE,
  student_id UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  requested_by UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
  request_type TEXT NOT NULL CHECK (request_type IN ('REVALUATION', 'RETOTALING', 'CORRECTION')),
  reason TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'UNDER_REVIEW', 'APPROVED', 'REJECTED', 'APPLIED')),
  reviewed_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
  reviewed_at TIMESTAMPTZ,
  reviewer_remarks TEXT,
  revised_marks_payload JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE public.result_revisions
  ADD CONSTRAINT fk_result_revisions_revaluation_request
  FOREIGN KEY (revaluation_request_id) REFERENCES public.revaluation_requests(id) ON DELETE SET NULL;

-- 35. ranking_runs
CREATE TABLE public.ranking_runs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  institution_id UUID NOT NULL REFERENCES public.institutions(id) ON DELETE CASCADE,
  exam_id UUID REFERENCES public.exams(id) ON DELETE SET NULL,
  academic_year_id UUID NOT NULL REFERENCES public.academic_years(id) ON DELETE RESTRICT,
  semester_id UUID REFERENCES public.semesters(id) ON DELETE RESTRICT,
  scope_type TEXT NOT NULL CHECK (scope_type IN ('OVERALL_SEMESTER', 'DEPARTMENT', 'PROGRAM_CLASS', 'SECTION', 'SUBJECT', 'BATCH', 'EXAM', 'HISTORICAL')),
  scope_id UUID,
  criteria TEXT NOT NULL DEFAULT 'SGPA' CHECK (criteria IN ('SGPA', 'CGPA', 'PERCENTAGE', 'TOTAL_MARKS', 'SUBJECT_MARKS')),
  tie_break_policy TEXT NOT NULL DEFAULT 'COMPETITION' CHECK (tie_break_policy IN ('COMPETITION', 'DENSE', 'SECONDARY_PERCENTAGE')),
  is_preview BOOLEAN NOT NULL DEFAULT false,
  is_official BOOLEAN NOT NULL DEFAULT false,
  computed_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
  computed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 36. ranking_entries
CREATE TABLE public.ranking_entries (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  ranking_run_id UUID NOT NULL REFERENCES public.ranking_runs(id) ON DELETE CASCADE,
  student_id UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  result_id UUID REFERENCES public.results(id) ON DELETE SET NULL,
  rank_position INT NOT NULL CHECK (rank_position >= 1),
  score_value NUMERIC(9,2) NOT NULL,
  tie_count INT NOT NULL DEFAULT 1 CHECK (tie_count >= 1),
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (ranking_run_id, student_id)
);

-- 37. file_assets
CREATE TABLE public.file_assets (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  institution_id UUID NOT NULL REFERENCES public.institutions(id) ON DELETE CASCADE,
  bucket TEXT NOT NULL CHECK (bucket IN ('reports', 'imports', 'avatars')),
  storage_path TEXT NOT NULL UNIQUE,
  original_filename TEXT NOT NULL,
  mime_type TEXT NOT NULL,
  size_bytes BIGINT NOT NULL CHECK (size_bytes >= 0),
  checksum_sha256 TEXT,
  visibility TEXT NOT NULL DEFAULT 'PRIVATE' CHECK (visibility IN ('PRIVATE', 'INSTITUTION')),
  owner_profile_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
  entity_type TEXT,
  entity_id UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE public.institutions
  ADD CONSTRAINT fk_institutions_logo_file
  FOREIGN KEY (logo_file_id) REFERENCES public.file_assets(id) ON DELETE SET NULL;

ALTER TABLE public.profiles
  ADD CONSTRAINT fk_profiles_avatar_file
  FOREIGN KEY (avatar_file_id) REFERENCES public.file_assets(id) ON DELETE SET NULL;

ALTER TABLE public.students
  ADD CONSTRAINT fk_students_photo_file
  FOREIGN KEY (photo_file_id) REFERENCES public.file_assets(id) ON DELETE SET NULL;

ALTER TABLE public.marks_import_batches
  ADD CONSTRAINT fk_marks_import_batches_file_asset
  FOREIGN KEY (file_asset_id) REFERENCES public.file_assets(id) ON DELETE SET NULL;

-- 38. async_jobs
CREATE TABLE public.async_jobs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  institution_id UUID NOT NULL REFERENCES public.institutions(id) ON DELETE CASCADE,
  job_type TEXT NOT NULL CHECK (job_type IN ('REPORT_PDF', 'EXPORT_CSV', 'EXPORT_XLSX', 'RESULT_CALC', 'SCHEDULED_PUBLISH')),
  status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'RUNNING', 'COMPLETED', 'FAILED')),
  requested_by UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
  payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  result_file_asset_id UUID REFERENCES public.file_assets(id) ON DELETE SET NULL,
  result_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  error_message TEXT,
  started_at TIMESTAMPTZ,
  completed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 39. audit_logs (immutable append-only)
CREATE TABLE public.audit_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  actor_profile_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
  actor_email TEXT,
  actor_role TEXT,
  action TEXT NOT NULL,
  resource_type TEXT NOT NULL,
  resource_id TEXT,
  department_id UUID REFERENCES public.departments(id) ON DELETE SET NULL,
  status TEXT NOT NULL DEFAULT 'SUCCESS' CHECK (status IN ('SUCCESS', 'DENIED', 'ERROR')),
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  ip_address TEXT,
  user_agent TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 40. notifications
CREATE TABLE public.notifications (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  recipient_profile_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  title TEXT NOT NULL,
  message TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT 'SYSTEM' CHECK (category IN ('RESULT', 'MARKS', 'REVALUATION', 'SYSTEM', 'EXAM')),
  link_url TEXT,
  is_read BOOLEAN NOT NULL DEFAULT false,
  read_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

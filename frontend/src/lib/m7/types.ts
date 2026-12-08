export type ExamType =
  | "REGULAR"
  | "MID_SEM"
  | "END_SEM"
  | "SUPPLEMENTARY"
  | "SPECIAL";

export type ExamStatus =
  | "DRAFT"
  | "SCHEDULED"
  | "ONGOING"
  | "MARKS_ENTRY"
  | "VERIFICATION"
  | "COMPLETED"
  | "ARCHIVED";

export type ComponentType =
  | "INTERNAL_ASSESSMENT"
  | "MID_SEMESTER"
  | "END_SEMESTER"
  | "PRACTICAL"
  | "LABORATORY"
  | "VIVA"
  | "PROJECT";

export type RegistrationStatus =
  | "REGISTERED"
  | "DEBARRED"
  | "ABSENT"
  | "MALPRACTICE"
  | "WITHHELD";

export type MarkWorkflowStatus = "DRAFT" | "SUBMITTED" | "VERIFIED" | "LOCKED";

export type LifecycleStatus =
  | "DRAFT"
  | "SUBMITTED"
  | "VERIFIED"
  | "CALCULATED"
  | "APPROVED"
  | "PUBLISHED"
  | "ARCHIVED";

export type ResultStatus =
  | "PASS"
  | "FAIL"
  | "ABSENT"
  | "WITHHELD"
  | "INCOMPLETE"
  | "MALPRACTICE";

export type RevaluationRequestType = "REVALUATION" | "RETOTALING" | "CORRECTION";

export type RevaluationStatus =
  | "PENDING"
  | "UNDER_REVIEW"
  | "APPROVED"
  | "REJECTED"
  | "APPLIED";

export type RankingScopeType =
  | "OVERALL_SEMESTER"
  | "DEPARTMENT"
  | "PROGRAM_CLASS"
  | "SECTION"
  | "SUBJECT"
  | "BATCH"
  | "EXAM"
  | "HISTORICAL";

export type RankingCriteria =
  | "SGPA"
  | "CGPA"
  | "PERCENTAGE"
  | "TOTAL_MARKS"
  | "SUBJECT_MARKS";

export type TieBreakPolicy =
  | "COMPETITION"
  | "DENSE"
  | "SECONDARY_PERCENTAGE";

export type ReportTemplateType =
  | "INDIVIDUAL_MARKSHEET"
  | "SEMESTER_TRANSCRIPT"
  | "ACADEMIC_PERFORMANCE_REPORT"
  | "DEPARTMENT_SUMMARY"
  | "MERIT_LIST"
  | "EXAM_STATISTICS";

export type ExportScopeType =
  | "RESULTS"
  | "MARKS"
  | "MERIT_LIST"
  | "EXAM_STATISTICS";

export interface ExamComponentItem {
  id: string;
  exam_id: string;
  course_offering_id: string;
  course_code?: string | null;
  course_title?: string | null;
  component_type: ComponentType;
  name: string;
  max_marks: string | number;
  passing_marks: string | number;
  weight_percentage: string | number;
  is_mandatory_to_pass: boolean;
  assigned_faculty_id?: string | null;
  assigned_faculty_name?: string | null;
  display_order: number;
  created_at?: string;
  updated_at?: string;
}

export interface ExamItem {
  id: string;
  institution_id: string;
  name: string;
  exam_code: string;
  exam_type: ExamType;
  academic_year_id: string;
  academic_year_name?: string | null;
  semester_id: string;
  semester_name?: string | null;
  semester_number?: number | null;
  department_id?: string | null;
  department_code?: string | null;
  department_name?: string | null;
  program_id?: string | null;
  program_code?: string | null;
  program_name?: string | null;
  course_offering_id?: string | null;
  marks_entry_deadline?: string | null;
  eligibility_min_attendance_pct: string | number;
  status: ExamStatus;
  created_by?: string | null;
  created_at: string;
  updated_at: string;
  components?: ExamComponentItem[];
  registration_count?: number;
}

export interface ExamRegistrationItem {
  id: string;
  exam_id: string;
  student_id: string;
  student_uid?: string | null;
  roll_number?: string | null;
  student_name?: string | null;
  course_offering_id: string;
  course_code?: string | null;
  course_title?: string | null;
  hall_ticket_number?: string | null;
  is_eligible: boolean;
  ineligibility_reason?: string | null;
  registration_status: RegistrationStatus;
  created_at: string;
  updated_at: string;
}

export interface ExamEligibilitySummary {
  exam_id: string;
  min_attendance_pct: string;
  total_registrations: number;
  eligible_count: number;
  ineligible_count: number;
  registrations: ExamRegistrationItem[];
}

export interface MarksGridComponentMeta {
  id: string;
  component_type: ComponentType;
  name: string;
  max_marks: string;
  passing_marks: string;
  weight_percentage: string;
  is_mandatory_to_pass: boolean;
}

export interface MarksGridCell {
  mark_id: string | null;
  marks_obtained: string | null;
  is_absent: boolean;
  remarks: string | null;
  workflow_status: MarkWorkflowStatus;
}

export interface MarksGridRow {
  exam_registration_id: string;
  student_id: string;
  student_uid: string;
  roll_number: string;
  student_name: string;
  hall_ticket_number?: string | null;
  is_eligible: boolean;
  registration_status: RegistrationStatus;
  components: Record<string, MarksGridCell>;
}

export interface MarksGridResponse {
  exam_id: string;
  exam_code: string;
  exam_name: string;
  course_offering_id: string;
  course_code?: string | null;
  course_title?: string | null;
  components: MarksGridComponentMeta[];
  rows: MarksGridRow[];
}

export interface MarksImportUploadResponse {
  batch_id: string;
  file_asset_id: string;
  exam_id: string;
  course_offering_id: string;
  exam_component_id?: string | null;
  status: string;
  total_rows: number;
  headers: string[];
  sample_rows: Array<Record<string, unknown>>;
}

export interface MarksStagingRecord {
  id: string;
  batch_id: string;
  row_number: number;
  raw_payload: Record<string, unknown>;
  resolved_student_id?: string | null;
  resolved_registration_id?: string | null;
  resolved_component_id?: string | null;
  parsed_marks?: string | null;
  is_absent: boolean;
  validation_status: "VALID" | "ERROR";
  validation_errors: string[];
}

export interface MarksImportStageResponse {
  batch_id: string;
  status: string;
  total_rows: number;
  valid_rows: number;
  error_rows: number;
  rows: MarksStagingRecord[];
}

export interface MarksImportPreviewResponse {
  batch_id: string;
  exam_id: string;
  course_offering_id: string;
  exam_component_id?: string | null;
  status: string;
  column_mapping: Record<string, string>;
  total_rows: number;
  valid_rows: number;
  error_rows: number;
  rows: MarksStagingRecord[];
}

export interface MarksImportCommitResponse {
  batch_id: string;
  status: string;
  committed_count: number;
  committed_at: string;
}

export interface MarksHistoryItem {
  id: string;
  mark_id: string;
  exam_registration_id: string;
  exam_component_id: string;
  student_id: string;
  roll_number: string;
  student_name: string;
  course_code: string;
  course_title: string;
  component_name: string;
  action: "CREATE" | "UPDATE" | "SUBMIT" | "VERIFY" | "LOCK" | "UNLOCK" | "CORRECT" | string;
  old_marks: string | null;
  new_marks: string | null;
  old_is_absent: boolean | null;
  new_is_absent: boolean | null;
  old_status: string | null;
  new_status: string | null;
  reason?: string | null;
  changed_by?: string | null;
  changed_at: string;
}

export interface GradeBandItem {
  id?: string;
  grade_scheme_id?: string;
  min_percentage: string | number;
  max_percentage: string | number;
  grade_letter: string;
  grade_point: string | number;
  is_pass: boolean;
  remarks?: string | null;
  display_order: number;
}

export interface GradeSchemeItem {
  id: string;
  institution_id: string;
  program_id?: string | null;
  academic_year_id?: string | null;
  name: string;
  code: string;
  version: number;
  rounding_scale: number;
  rounding_mode: string;
  pass_percentage: string | number;
  is_default: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
  bands: GradeBandItem[];
}

export interface ResultPublicationItem {
  id: string;
  institution_id: string;
  exam_id: string;
  academic_year_id: string;
  semester_id: string;
  department_id?: string | null;
  program_id?: string | null;
  title: string;
  lifecycle_status: LifecycleStatus;
  scheduled_publish_at?: string | null;
  published_at?: string | null;
  approved_by?: string | null;
  published_by?: string | null;
  notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ComponentBreakdownEntry {
  component_id?: string;
  component_type?: string;
  name?: string;
  max_marks?: number | string;
  passing_marks?: number | string;
  weight_percentage?: number | string;
  marks_obtained?: number | string | null;
  is_absent?: boolean;
  passed?: boolean;
  status?: string;
  [key: string]: unknown;
}

export interface ResultSubjectItem {
  id: string;
  course_offering_id: string;
  course_id: string;
  course_code?: string | null;
  course_title?: string | null;
  exam_registration_id: string;
  raw_marks_obtained: string;
  raw_max_marks: string;
  weighted_percentage: string;
  grade_letter: string;
  grade_point: string;
  credits: string;
  credits_earned: string;
  component_breakdown?: ComponentBreakdownEntry[] | Record<string, unknown> | null;
  subject_status: ResultStatus | string;
  is_backlog: boolean;
}

export interface ResultItem {
  id: string;
  institution_id: string;
  student_id: string;
  student_uid?: string | null;
  roll_number?: string | null;
  registration_number?: string | null;
  student_name?: string | null;
  exam_id: string;
  exam_code?: string | null;
  exam_name?: string | null;
  academic_year_id: string;
  academic_year_name?: string | null;
  semester_id: string;
  semester_name?: string | null;
  semester_number?: number | null;
  department_id: string;
  department_code?: string | null;
  department_name?: string | null;
  program_id: string;
  program_code?: string | null;
  program_name?: string | null;
  batch_id: string;
  batch_name?: string | null;
  section_id?: string | null;
  section_name?: string | null;
  publication_id?: string | null;
  total_marks_obtained: string;
  max_total_marks: string;
  percentage: string;
  sgpa: string;
  cgpa: string;
  credits_attempted: string;
  credits_earned: string;
  backlog_count: number;
  result_status: ResultStatus;
  lifecycle_status: LifecycleStatus;
  is_published: boolean;
  published_at?: string | null;
  calculation_version: string;
  grading_scheme_id?: string | null;
  grading_scheme_version?: number | null;
  calculated_at: string;
  academic_context?: Record<string, unknown> | null;
  current_revision_no: number;
  subjects?: ResultSubjectItem[];
}

export interface ResultPreviewStudent {
  student_id: string;
  roll_number: string;
  student_name: string;
  total_marks_obtained: string;
  max_total_marks: string;
  percentage: string;
  sgpa: string;
  cgpa: string;
  credits_attempted: string;
  credits_earned: string;
  backlog_count: number;
  result_status: ResultStatus;
  subjects: Array<{
    course_offering_id: string;
    course_id: string;
    raw_marks_obtained: string;
    raw_max_marks: string;
    weighted_percentage: string;
    grade_letter: string;
    grade_point: string;
    credits: string;
    credits_earned: string;
    subject_status: string;
    is_backlog: boolean;
  }>;
}

export interface ResultPreviewResponse {
  is_preview: boolean;
  exam_id: string;
  exam_code: string;
  grading_scheme_id: string;
  grading_scheme_version: number;
  calculation_version: string;
  student_count: number;
  results: ResultPreviewStudent[];
}

export interface ResultRevisionItem {
  id: string;
  result_id: string;
  revision_no: number;
  previous_snapshot: Record<string, unknown>;
  new_snapshot: Record<string, unknown>;
  reason: string;
  revaluation_request_id?: string | null;
  changed_by?: string | null;
  changed_at: string;
}

export interface RevaluationRequestItem {
  id: string;
  result_id: string;
  result_subject_id?: string | null;
  student_id: string;
  student_name?: string | null;
  roll_number?: string | null;
  exam_id?: string | null;
  exam_code?: string | null;
  course_code?: string | null;
  course_title?: string | null;
  requested_by: string;
  request_type: RevaluationRequestType;
  reason: string;
  status: RevaluationStatus;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  reviewer_remarks?: string | null;
  revised_marks_payload?: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface RankingEntryItem {
  id: string;
  student_id: string;
  student_uid: string;
  roll_number: string;
  student_name: string;
  department_code: string;
  program_code: string;
  batch_name: string;
  section_name?: string | null;
  result_id?: string | null;
  rank_position: number;
  score_value: string;
  tie_count: number;
  metadata?: Record<string, unknown> | null;
}

export interface RankingRunItem {
  id: string;
  institution_id: string;
  exam_id?: string | null;
  exam_code?: string | null;
  exam_name?: string | null;
  academic_year_id: string;
  academic_year_name?: string | null;
  semester_id?: string | null;
  semester_name?: string | null;
  scope_type: RankingScopeType;
  scope_id?: string | null;
  criteria: RankingCriteria;
  tie_break_policy: TieBreakPolicy;
  is_preview: boolean;
  is_official: boolean;
  computed_by?: string | null;
  computed_at: string;
  entries?: RankingEntryItem[];
  entry_count?: number;
}

export interface ReportJobItem {
  id: string;
  job_id: string;
  institution_id: string;
  job_type: "REPORT_PDF" | "EXPORT_CSV" | "EXPORT_XLSX" | string;
  status: "PENDING" | "RUNNING" | "COMPLETED" | "FAILED" | string;
  requested_by: string;
  payload: Record<string, unknown>;
  file_asset_id?: string | null;
  signed_url?: string | null;
  filename?: string | null;
  result_metadata?: Record<string, unknown> | null;
  error_message?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  created_at: string;
}

export interface ReportHistoryItem {
  id: string;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  entity_type?: string | null;
  entity_id?: string | null;
  visibility: string;
  signed_url: string;
  created_at: string;
}

import { apiDownload, apiFetch, apiUpload } from "@/lib/api-client";
import type { ApiEnvelope } from "@/lib/types";
import type {
  ComponentType,
  ExamComponentItem,
  ExamEligibilitySummary,
  ExamItem,
  ExamRegistrationItem,
  ExamStatus,
  ExamType,
  ExportScopeType,
  GradeBandItem,
  GradeSchemeItem,
  MarksGridResponse,
  MarksHistoryItem,
  MarksImportCommitResponse,
  MarksImportPreviewResponse,
  MarksImportStageResponse,
  MarksImportUploadResponse,
  RankingCriteria,
  RankingRunItem,
  RankingScopeType,
  RegistrationStatus,
  ReportHistoryItem,
  ReportJobItem,
  ReportTemplateType,
  ResultItem,
  ResultPreviewResponse,
  ResultPublicationItem,
  ResultRevisionItem,
  RevaluationRequestItem,
  RevaluationRequestType,
  TieBreakPolicy,
} from "./types";

// --- Examinations ---
export interface ExamListParams {
  page?: number;
  page_size?: number;
  search?: string;
  exam_type?: string;
  status?: string;
  academic_year_id?: string;
  semester_id?: string;
  department_id?: string;
  program_id?: string;
}

export interface ExamPayload {
  name: string;
  exam_code: string;
  exam_type: ExamType;
  academic_year_id: string;
  semester_id: string;
  department_id?: string | null;
  program_id?: string | null;
  course_offering_id?: string | null;
  marks_entry_deadline?: string | null;
  eligibility_min_attendance_pct?: number;
  status?: ExamStatus;
}

export function listExams(params?: ExamListParams): Promise<ApiEnvelope<ExamItem[]>> {
  return apiFetch<ExamItem[]>("/exams", { params: params as Record<string, string | number | undefined> });
}

export function getExam(examId: string): Promise<ApiEnvelope<ExamItem>> {
  return apiFetch<ExamItem>(`/exams/${examId}`);
}

export function createExam(payload: ExamPayload): Promise<ApiEnvelope<ExamItem>> {
  return apiFetch<ExamItem>("/exams", { method: "POST", body: payload });
}

export function updateExam(
  examId: string,
  payload: Partial<ExamPayload>
): Promise<ApiEnvelope<ExamItem>> {
  return apiFetch<ExamItem>(`/exams/${examId}`, { method: "PATCH", body: payload });
}

// Exam Components
export interface ExamComponentPayload {
  course_offering_id: string;
  component_type: ComponentType;
  name: string;
  max_marks: number;
  passing_marks: number;
  weight_percentage: number;
  is_mandatory_to_pass: boolean;
  assigned_faculty_id?: string | null;
  display_order: number;
}

export function listExamComponents(
  examId: string,
  courseOfferingId?: string
): Promise<ApiEnvelope<ExamComponentItem[]>> {
  return apiFetch<ExamComponentItem[]>(`/exams/${examId}/components`, {
    params: { course_offering_id: courseOfferingId },
  });
}

export function createExamComponent(
  examId: string,
  payload: ExamComponentPayload
): Promise<ApiEnvelope<ExamComponentItem>> {
  return apiFetch<ExamComponentItem>(`/exams/${examId}/components`, {
    method: "POST",
    body: payload,
  });
}

export function replaceExamComponents(
  examId: string,
  courseOfferingId: string,
  components: ExamComponentPayload[]
): Promise<ApiEnvelope<ExamComponentItem[]>> {
  return apiFetch<ExamComponentItem[]>(`/exams/${examId}/components`, {
    method: "PUT",
    body: {
      course_offering_id: courseOfferingId,
      components,
    },
  });
}

export function updateExamComponent(
  examId: string,
  componentId: string,
  payload: Partial<Omit<ExamComponentPayload, "course_offering_id">>
): Promise<ApiEnvelope<ExamComponentItem>> {
  return apiFetch<ExamComponentItem>(`/exams/${examId}/components/${componentId}`, {
    method: "PATCH",
    body: payload,
  });
}

export function deleteExamComponent(
  examId: string,
  componentId: string
): Promise<ApiEnvelope<{ deleted: boolean; id: string }>> {
  return apiFetch<{ deleted: boolean; id: string }>(
    `/exams/${examId}/components/${componentId}`,
    { method: "DELETE" }
  );
}

// Exam Registrations & Eligibility
export function listExamRegistrations(
  examId: string,
  params?: {
    course_offering_id?: string;
    registration_status?: string;
    is_eligible?: boolean;
    page?: number;
    page_size?: number;
  }
): Promise<ApiEnvelope<ExamRegistrationItem[]>> {
  return apiFetch<ExamRegistrationItem[]>(`/exams/${examId}/registrations`, {
    params,
  });
}

export function syncExamRegistrations(
  examId: string,
  courseOfferingId?: string
): Promise<
  ApiEnvelope<{
    synced: boolean;
    created_count: number;
    registrations: ExamRegistrationItem[];
  }>
> {
  return apiFetch(`/exams/${examId}/registrations`, {
    method: "POST",
    body: {
      auto_sync: true,
      course_offering_id: courseOfferingId || null,
    },
  });
}

export function createExamRegistration(
  examId: string,
  payload: {
    student_id: string;
    course_offering_id: string;
    hall_ticket_number?: string | null;
    is_eligible?: boolean;
    ineligibility_reason?: string | null;
    registration_status?: RegistrationStatus;
  }
): Promise<ApiEnvelope<ExamRegistrationItem>> {
  return apiFetch<ExamRegistrationItem>(`/exams/${examId}/registrations`, {
    method: "POST",
    body: { auto_sync: false, ...payload },
  });
}

export function updateExamRegistration(
  examId: string,
  registrationId: string,
  payload: {
    hall_ticket_number?: string | null;
    is_eligible?: boolean;
    ineligibility_reason?: string | null;
    registration_status?: RegistrationStatus;
  }
): Promise<ApiEnvelope<ExamRegistrationItem>> {
  return apiFetch<ExamRegistrationItem>(
    `/exams/${examId}/registrations/${registrationId}`,
    { method: "PATCH", body: payload }
  );
}

export function getExamEligibility(
  examId: string,
  courseOfferingId?: string
): Promise<ApiEnvelope<ExamEligibilitySummary>> {
  return apiFetch<ExamEligibilitySummary>(`/exams/${examId}/eligibility`, {
    params: { course_offering_id: courseOfferingId },
  });
}

export function evaluateExamEligibility(
  examId: string,
  payload: {
    course_offering_id?: string | null;
    min_attendance_pct?: number;
    records: Array<{
      registration_id?: string;
      student_id?: string;
      course_offering_id?: string;
      attendance_pct?: number;
      is_eligible?: boolean;
      ineligibility_reason?: string | null;
      registration_status?: RegistrationStatus;
    }>;
  }
): Promise<ApiEnvelope<ExamEligibilitySummary>> {
  return apiFetch<ExamEligibilitySummary>(`/exams/${examId}/eligibility`, {
    method: "POST",
    body: payload,
  });
}

// --- Marks Management ---
export function getMarksGrid(params: {
  exam_id: string;
  course_offering_id: string;
  exam_component_id?: string;
  section_id?: string;
}): Promise<ApiEnvelope<MarksGridResponse>> {
  return apiFetch<MarksGridResponse>("/marks/grid", { params });
}

export function saveMarksGrid(payload: {
  exam_id: string;
  course_offering_id: string;
  entries: Array<{
    exam_registration_id: string;
    exam_component_id: string;
    marks_obtained: number | null;
    is_absent: boolean;
    remarks?: string | null;
  }>;
}): Promise<ApiEnvelope<{ saved_count: number }>> {
  return apiFetch<{ saved_count: number }>("/marks/grid", {
    method: "PUT",
    body: payload,
  });
}

export function transitionMarksWorkflow(
  action: "submit" | "verify" | "lock",
  payload: {
    exam_id?: string;
    course_offering_id?: string;
    exam_component_id?: string;
    mark_ids?: string[];
    reason?: string;
  }
): Promise<
  ApiEnvelope<{
    transitioned_count: number;
    workflow_status: string;
    mark_ids: string[];
  }>
> {
  return apiFetch(`/marks/${action}`, { method: "POST", body: payload });
}

export function correctMark(payload: {
  mark_id?: string;
  exam_registration_id?: string;
  exam_component_id?: string;
  marks_obtained: number | null;
  is_absent: boolean;
  remarks?: string | null;
  reason: string;
}): Promise<ApiEnvelope<Record<string, unknown>>> {
  return apiFetch("/marks/correct", { method: "POST", body: payload });
}

export function uploadMarksImport(params: {
  file: File;
  exam_id: string;
  course_offering_id: string;
  exam_component_id?: string;
}): Promise<ApiEnvelope<MarksImportUploadResponse>> {
  const fd = new FormData();
  fd.append("file", params.file);
  fd.append("exam_id", params.exam_id);
  fd.append("course_offering_id", params.course_offering_id);
  if (params.exam_component_id) {
    fd.append("exam_component_id", params.exam_component_id);
  }
  return apiUpload<MarksImportUploadResponse>("/marks/import/upload", fd);
}

export function stageMarksImport(
  batchId: string,
  columnMapping: Record<string, string>
): Promise<ApiEnvelope<MarksImportStageResponse>> {
  return apiFetch<MarksImportStageResponse>(`/marks/import/${batchId}/stage`, {
    method: "POST",
    body: { column_mapping: columnMapping },
  });
}

export function previewMarksImport(
  batchId: string
): Promise<ApiEnvelope<MarksImportPreviewResponse>> {
  return apiFetch<MarksImportPreviewResponse>(`/marks/import/${batchId}/preview`);
}

export function commitMarksImport(
  batchId: string
): Promise<ApiEnvelope<MarksImportCommitResponse>> {
  return apiFetch<MarksImportCommitResponse>(`/marks/import/${batchId}/commit`, {
    method: "POST",
  });
}

export function listMarksHistory(params?: {
  exam_id?: string;
  course_offering_id?: string;
  exam_component_id?: string;
  student_id?: string;
  action?: string;
  page?: number;
  page_size?: number;
}): Promise<ApiEnvelope<MarksHistoryItem[]>> {
  return apiFetch<MarksHistoryItem[]>("/marks/history", { params });
}

// --- Grade Schemes ---
export function listGradeSchemes(params?: {
  program_id?: string;
  academic_year_id?: string;
  is_active?: boolean;
}): Promise<ApiEnvelope<GradeSchemeItem[]>> {
  return apiFetch<GradeSchemeItem[]>("/grade-schemes", { params });
}

export function createGradeScheme(payload: {
  program_id?: string | null;
  academic_year_id?: string | null;
  name: string;
  code: string;
  version?: number;
  rounding_scale?: number;
  pass_percentage?: number;
  is_default?: boolean;
  is_active?: boolean;
  bands?: GradeBandItem[];
}): Promise<ApiEnvelope<GradeSchemeItem>> {
  return apiFetch<GradeSchemeItem>("/grade-schemes", {
    method: "POST",
    body: payload,
  });
}

export function updateGradeScheme(
  schemeId: string,
  payload: {
    name?: string;
    pass_percentage?: number;
    rounding_scale?: number;
    is_default?: boolean;
    is_active?: boolean;
  }
): Promise<ApiEnvelope<GradeSchemeItem>> {
  return apiFetch<GradeSchemeItem>(`/grade-schemes/${schemeId}`, {
    method: "PATCH",
    body: payload,
  });
}

export function replaceGradeBands(
  schemeId: string,
  bands: GradeBandItem[]
): Promise<ApiEnvelope<GradeSchemeItem>> {
  return apiFetch<GradeSchemeItem>(`/grade-schemes/${schemeId}/bands`, {
    method: "PUT",
    body: { bands },
  });
}

// --- Results & Lifecycle ---
export function listResults(params?: {
  exam_id?: string;
  semester_id?: string;
  academic_year_id?: string;
  department_id?: string;
  program_id?: string;
  result_status?: string;
  is_published?: boolean;
  page?: number;
  page_size?: number;
}): Promise<ApiEnvelope<ResultItem[]>> {
  return apiFetch<ResultItem[]>("/results", { params });
}

export function getResultDetail(resultId: string): Promise<ApiEnvelope<ResultItem>> {
  return apiFetch<ResultItem>(`/results/${resultId}`);
}

export function getStudentResults(studentId: string): Promise<ApiEnvelope<ResultItem[]>> {
  return apiFetch<ResultItem[]>(`/results/student/${studentId}`);
}

export function previewResults(payload: {
  exam_id: string;
  department_id?: string | null;
  program_id?: string | null;
  grade_scheme_id?: string | null;
}): Promise<ApiEnvelope<ResultPreviewResponse>> {
  return apiFetch<ResultPreviewResponse>("/results/preview", {
    method: "POST",
    body: payload,
  });
}

export function calculateResults(payload: {
  exam_id: string;
  department_id?: string | null;
  program_id?: string | null;
  grade_scheme_id?: string | null;
  publication_id?: string | null;
  publication_title?: string | null;
}): Promise<
  ApiEnvelope<{
    publication: ResultPublicationItem;
    calculated_count: number;
    results: ResultItem[];
  }>
> {
  return apiFetch("/results/calculate", { method: "POST", body: payload });
}

export function listPublications(params?: {
  exam_id?: string;
  lifecycle_status?: string;
  department_id?: string;
  page?: number;
  page_size?: number;
}): Promise<ApiEnvelope<ResultPublicationItem[]>> {
  return apiFetch<ResultPublicationItem[]>("/results/publications", { params });
}

export function createPublication(payload: {
  exam_id: string;
  department_id?: string | null;
  program_id?: string | null;
  title: string;
  scheduled_publish_at?: string | null;
  notes?: string | null;
}): Promise<ApiEnvelope<ResultPublicationItem>> {
  return apiFetch<ResultPublicationItem>("/results/publications", {
    method: "POST",
    body: payload,
  });
}

export function updatePublication(
  pubId: string,
  payload: {
    title?: string;
    scheduled_publish_at?: string | null;
    notes?: string | null;
  }
): Promise<ApiEnvelope<ResultPublicationItem>> {
  return apiFetch<ResultPublicationItem>(`/results/publications/${pubId}`, {
    method: "PATCH",
    body: payload,
  });
}

export function processScheduledPublications(): Promise<
  ApiEnvelope<{
    processed_count: number;
    publications: Array<Record<string, unknown>>;
  }>
> {
  return apiFetch("/results/publications/process-scheduled", { method: "POST" });
}

export function transitionResultLifecycle(
  transition: "submit" | "verify" | "approve" | "publish" | "archive",
  payload: {
    publication_id?: string | null;
    exam_id?: string | null;
    department_id?: string | null;
    program_id?: string | null;
    scheduled_publish_at?: string | null;
    notes?: string | null;
  }
): Promise<ApiEnvelope<Record<string, unknown>>> {
  return apiFetch(`/results/lifecycle/${transition}`, {
    method: "POST",
    body: payload,
  });
}

export function reviseResult(
  resultId: string,
  payload: {
    reason: string;
    revaluation_request_id?: string | null;
    mark_updates: Array<{
      result_subject_id?: string | null;
      course_offering_id?: string | null;
      exam_component_id?: string | null;
      marks_obtained: number | null;
      is_absent: boolean;
      remarks?: string | null;
    }>;
  }
): Promise<ApiEnvelope<{ result: ResultItem; revision: ResultRevisionItem }>> {
  return apiFetch(`/results/${resultId}/revise`, {
    method: "POST",
    body: payload,
  });
}

export function listResultRevisions(
  resultId: string
): Promise<ApiEnvelope<ResultRevisionItem[]>> {
  return apiFetch<ResultRevisionItem[]>(`/results/${resultId}/revisions`);
}

// --- Revaluations ---
export function listRevaluations(params?: {
  status?: string;
  result_id?: string;
  page?: number;
  page_size?: number;
}): Promise<ApiEnvelope<RevaluationRequestItem[]>> {
  return apiFetch<RevaluationRequestItem[]>("/revaluations", { params });
}

export function createRevaluationRequest(payload: {
  result_id: string;
  result_subject_id?: string | null;
  request_type: RevaluationRequestType;
  reason: string;
}): Promise<ApiEnvelope<RevaluationRequestItem>> {
  return apiFetch<RevaluationRequestItem>("/revaluations", {
    method: "POST",
    body: payload,
  });
}

export function actionRevaluation(
  revId: string,
  action: "review" | "approve" | "reject",
  payload: {
    reviewer_remarks?: string | null;
    revised_marks_payload?: Record<string, unknown> | null;
  }
): Promise<ApiEnvelope<RevaluationRequestItem>> {
  return apiFetch<RevaluationRequestItem>(`/revaluations/${revId}/${action}`, {
    method: "POST",
    body: payload,
  });
}

export function applyRevaluation(
  revId: string,
  payload: {
    reason?: string | null;
    mark_updates?: Array<{
      result_subject_id?: string | null;
      course_offering_id?: string | null;
      exam_component_id?: string | null;
      marks_obtained: number | null;
      is_absent: boolean;
      remarks?: string | null;
    }>;
  }
): Promise<
  ApiEnvelope<{
    revaluation: RevaluationRequestItem;
    result: ResultItem;
    revision_no: number;
  }>
> {
  return apiFetch(`/revaluations/${revId}/apply`, {
    method: "POST",
    body: payload,
  });
}

// --- Rankings ---
export function computeRanking(payload: {
  exam_id?: string | null;
  academic_year_id: string;
  semester_id?: string | null;
  scope_type: RankingScopeType;
  scope_id?: string | null;
  criteria: RankingCriteria;
  tie_break_policy: TieBreakPolicy;
  preview: boolean;
  limit?: number | null;
}): Promise<ApiEnvelope<RankingRunItem>> {
  return apiFetch<RankingRunItem>("/rankings/compute", {
    method: "POST",
    body: payload,
  });
}

export function listRankingRuns(params?: {
  exam_id?: string;
  academic_year_id?: string;
  semester_id?: string;
  scope_type?: string;
  is_official?: boolean;
  page?: number;
  page_size?: number;
}): Promise<ApiEnvelope<RankingRunItem[]>> {
  return apiFetch<RankingRunItem[]>("/rankings/runs", { params });
}

export function getRankingRun(runId: string): Promise<ApiEnvelope<RankingRunItem>> {
  return apiFetch<RankingRunItem>(`/rankings/runs/${runId}`);
}

export function getToppers(params?: {
  exam_id?: string;
  academic_year_id?: string;
  semester_id?: string;
  scope_type?: string;
  scope_id?: string;
  limit?: number;
}): Promise<
  ApiEnvelope<{
    run: RankingRunItem | null;
    toppers: RankingRunItem["entries"];
  }>
> {
  return apiFetch("/rankings/toppers", { params });
}

// --- Reports & Exports ---
export function generateReportPdf(payload: {
  template_type: ReportTemplateType;
  exam_id?: string | null;
  student_id?: string | null;
  result_id?: string | null;
  department_id?: string | null;
  program_id?: string | null;
  academic_year_id?: string | null;
  semester_id?: string | null;
  ranking_run_id?: string | null;
  title?: string | null;
}): Promise<ApiEnvelope<ReportJobItem>> {
  return apiFetch<ReportJobItem>("/reports/generate", {
    method: "POST",
    body: payload,
  });
}

export function exportReportData(
  format: "csv" | "xlsx",
  payload: {
    export_scope: ExportScopeType;
    exam_id?: string | null;
    department_id?: string | null;
    program_id?: string | null;
    academic_year_id?: string | null;
    semester_id?: string | null;
    course_offering_id?: string | null;
    ranking_run_id?: string | null;
    title?: string | null;
  }
): Promise<ApiEnvelope<ReportJobItem>> {
  return apiFetch<ReportJobItem>(`/reports/export-${format}`, {
    method: "POST",
    body: payload,
  });
}

export function listReportJobs(params?: {
  status?: string;
  job_type?: string;
  page?: number;
  page_size?: number;
}): Promise<ApiEnvelope<ReportJobItem[]>> {
  return apiFetch<ReportJobItem[]>("/reports/jobs", { params });
}

export function getReportJob(jobId: string): Promise<ApiEnvelope<ReportJobItem>> {
  return apiFetch<ReportJobItem>(`/reports/jobs/${jobId}`);
}

export function listReportHistory(params?: {
  page?: number;
  page_size?: number;
}): Promise<ApiEnvelope<ReportHistoryItem[]>> {
  return apiFetch<ReportHistoryItem[]>("/reports/history", { params });
}

export function downloadSignedReport(signedUrl: string, filename = "report"): Promise<void> {
  return apiDownload(signedUrl, filename);
}

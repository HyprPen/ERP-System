"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CheckCircle2,
  Clock,
  Download,
  FileSpreadsheet,
  FileText,
  Loader2,
  RefreshCw,
  XCircle,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { formatDateTime, getStatusBadgeTone } from "@/lib/formatters";
import type {
  AcademicYear,
  CourseOffering,
  Department,
  PageMeta,
  Program,
  Semester,
  Student,
} from "@/lib/types";
import {
  downloadSignedReport,
  exportReportData,
  generateReportPdf,
  getReportJob,
  listExams,
  listRankingRuns,
  listReportHistory,
  listReportJobs,
} from "@/lib/m7/api";
import type {
  ExamItem,
  ExportScopeType,
  RankingRunItem,
  ReportHistoryItem,
  ReportJobItem,
  ReportTemplateType,
} from "@/lib/m7/types";
import { useToast } from "@/hooks/use-toast";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

const ALL_PDF_TEMPLATES: Array<{
  value: ReportTemplateType;
  label: string;
  description: string;
}> = [
  {
    value: "INDIVIDUAL_MARKSHEET",
    label: "Individual Marksheet",
    description: "Official statement of marks for a student & exam.",
  },
  {
    value: "SEMESTER_TRANSCRIPT",
    label: "Semester Transcript",
    description: "Consolidated multi-semester transcript for a student.",
  },
  {
    value: "ACADEMIC_PERFORMANCE_REPORT",
    label: "Academic Performance Report",
    description: "Aggregate performance & student-wise metrics.",
  },
  {
    value: "DEPARTMENT_SUMMARY",
    label: "Department Summary",
    description: "Department-scoped examination pass/fail & SGPA summary.",
  },
  {
    value: "MERIT_LIST",
    label: "Merit List",
    description: "Official merit list from a ranking run.",
  },
  {
    value: "EXAM_STATISTICS",
    label: "Examination Statistics",
    description: "Institutional exam-wide statistics & distribution.",
  },
];

const EXPORT_SCOPES: ExportScopeType[] = [
  "RESULTS",
  "MARKS",
  "MERIT_LIST",
  "EXAM_STATISTICS",
];

function formatBytes(bytes: number): string {
  if (!bytes) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function ReportsManager() {
  const { user, hasPermission, hasAnyPermission } = useAuth();
  const { toast } = useToast();

  const canGenerateAll = hasPermission("reports.generate");
  const canDownload = hasAnyPermission("reports.generate", "reports.download");

  const availableTemplates = useMemo(() => {
    if (canGenerateAll) return ALL_PDF_TEMPLATES;
    return ALL_PDF_TEMPLATES.filter(
      (t) =>
        t.value === "INDIVIDUAL_MARKSHEET" || t.value === "SEMESTER_TRANSCRIPT"
    );
  }, [canGenerateAll]);

  // Refs
  const [exams, setExams] = useState<ExamItem[]>([]);
  const [students, setStudents] = useState<Student[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [programs, setPrograms] = useState<Program[]>([]);
  const [academicYears, setAcademicYears] = useState<AcademicYear[]>([]);
  const [semesters, setSemesters] = useState<Semester[]>([]);
  const [offerings, setOfferings] = useState<CourseOffering[]>([]);
  const [rankingRuns, setRankingRuns] = useState<RankingRunItem[]>([]);

  // PDF Generator Form
  const [templateType, setTemplateType] = useState<ReportTemplateType>(
    "INDIVIDUAL_MARKSHEET"
  );
  const [pdfStudentId, setPdfStudentId] = useState(user?.student_id || "");
  const [pdfExamId, setPdfExamId] = useState("");
  const [pdfDeptId, setPdfDeptId] = useState("");
  const [pdfProgId, setPdfProgId] = useState("");
  const [pdfAyId, setPdfAyId] = useState("");
  const [pdfSemId, setPdfSemId] = useState("");
  const [pdfRunId, setPdfRunId] = useState("");
  const [pdfTitle, setPdfTitle] = useState("");
  const [submittingPdf, setSubmittingPdf] = useState(false);

  // Export Form
  const [exportScope, setExportScope] = useState<ExportScopeType>("RESULTS");
  const [expExamId, setExpExamId] = useState("");
  const [expDeptId, setExpDeptId] = useState("");
  const [expOfferingId, setExpOfferingId] = useState("");
  const [expRunId, setExpRunId] = useState("");
  const [submittingExport, setSubmittingExport] = useState<
    "csv" | "xlsx" | null
  >(null);

  // Live Active Job Polling
  const [activeJob, setActiveJob] = useState<ReportJobItem | null>(null);
  const pollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // History & Jobs
  const [history, setHistory] = useState<ReportHistoryItem[]>([]);
  const [historyMeta, setHistoryMeta] = useState<PageMeta | null>(null);
  const [historyPage, setHistoryPage] = useState(1);
  const [jobs, setJobs] = useState<ReportJobItem[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);

  const loadRefs = useCallback(async () => {
    const [exRes, stuRes, dRes, pRes, ayRes, semRes, offRes, runRes] =
      await Promise.allSettled([
        listExams({ page_size: 100 }),
        canGenerateAll
          ? apiFetch<Student[]>("/students", { params: { page_size: 200 } })
          : Promise.resolve({ data: [] as Student[] }),
        apiFetch<Department[]>("/academic/departments", { params: { page_size: 200 } }),
        apiFetch<Program[]>("/academic/programs", { params: { page_size: 200 } }),
        apiFetch<AcademicYear[]>("/academic/academic-years", { params: { page_size: 100 } }),
        apiFetch<Semester[]>("/academic/semesters", { params: { page_size: 200 } }),
        apiFetch<CourseOffering[]>("/academic/course-offerings", { params: { page_size: 200 } }),
        listRankingRuns({ page_size: 50 }),
      ]);

    if (exRes.status === "fulfilled") setExams(exRes.value.data || []);
    if (stuRes.status === "fulfilled") setStudents(stuRes.value.data || []);
    if (dRes.status === "fulfilled") setDepartments(dRes.value.data || []);
    if (pRes.status === "fulfilled") setPrograms(pRes.value.data || []);
    if (ayRes.status === "fulfilled") setAcademicYears(ayRes.value.data || []);
    if (semRes.status === "fulfilled") setSemesters(semRes.value.data || []);
    if (offRes.status === "fulfilled") setOfferings(offRes.value.data || []);
    if (runRes.status === "fulfilled") setRankingRuns(runRes.value.data || []);
  }, [canGenerateAll]);

  useEffect(() => {
    if (user?.student_id && !pdfStudentId) {
      setPdfStudentId(user.student_id);
    } else if (
      !user?.student_id &&
      user?.guardian_student_ids?.length &&
      !pdfStudentId
    ) {
      setPdfStudentId(user.guardian_student_ids[0]);
    }
  }, [user, pdfStudentId]);

  const loadHistoryAndJobs = useCallback(async () => {
    setLoadingHistory(true);
    try {
      const [hRes, jRes] = await Promise.allSettled([
        listReportHistory({ page: historyPage, page_size: 15 }),
        listReportJobs({ page_size: 10 }),
      ]);
      if (hRes.status === "fulfilled") {
        setHistory(hRes.value.data || []);
        setHistoryMeta(hRes.value.meta || null);
      }
      if (jRes.status === "fulfilled") {
        setJobs(jRes.value.data || []);
      }
    } finally {
      setLoadingHistory(false);
    }
  }, [historyPage]);

  useEffect(() => {
    if (canDownload) {
      void loadRefs();
      void loadHistoryAndJobs();
    } else {
      setLoadingHistory(false);
    }
  }, [canDownload, loadRefs, loadHistoryAndJobs]);

  useEffect(() => {
    return () => {
      if (pollTimerRef.current) clearTimeout(pollTimerRef.current);
    };
  }, []);

  const startPollingJob = useCallback(
    (initialJob: ReportJobItem) => {
      setActiveJob(initialJob);
      if (pollTimerRef.current) clearTimeout(pollTimerRef.current);

      const poll = async (jobId: string, attempt: number) => {
        try {
          const res = await getReportJob(jobId);
          const job = res.data;
          setActiveJob(job);
          if (job.status === "COMPLETED") {
            toast({
              title: "Report ready for download",
              description: job.filename || "Signed URL generated.",
              variant: "success",
            });
            void loadHistoryAndJobs();
            return;
          }
          if (job.status === "FAILED") {
            toast({
              title: "Report job failed",
              description: job.error_message || "Generation failed.",
              variant: "destructive",
            });
            void loadHistoryAndJobs();
            return;
          }
          if (attempt < 40) {
            pollTimerRef.current = setTimeout(() => {
              void poll(jobId, attempt + 1);
            }, 800);
          }
        } catch {
          // stop polling on error
        }
      };

      if (initialJob.status === "PENDING" || initialJob.status === "RUNNING") {
        pollTimerRef.current = setTimeout(() => {
          void poll(initialJob.job_id, 1);
        }, 600);
      }
    },
    [loadHistoryAndJobs, toast]
  );

  const handleGeneratePdf = async (e: React.FormEvent) => {
    e.preventDefault();
    if (
      (templateType === "INDIVIDUAL_MARKSHEET" ||
        templateType === "SEMESTER_TRANSCRIPT") &&
      !pdfStudentId
    ) {
      toast({
        title: "Student required",
        description: "Select a student for marksheet or transcript generation.",
        variant: "warning",
      });
      return;
    }

    setSubmittingPdf(true);
    try {
      const res = await generateReportPdf({
        template_type: templateType,
        student_id: pdfStudentId || null,
        exam_id: pdfExamId || null,
        department_id: pdfDeptId || null,
        program_id: pdfProgId || null,
        academic_year_id: pdfAyId || null,
        semester_id: pdfSemId || null,
        ranking_run_id: pdfRunId || null,
        title: pdfTitle.trim() || null,
      });
      toast({
        title: "Report job queued",
        description: `Job ${res.data.job_id} started.`,
      });
      startPollingJob(res.data);
    } catch (err) {
      toast({
        title: "Report generation failed",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setSubmittingPdf(false);
    }
  };

  const handleExport = async (format: "csv" | "xlsx") => {
    setSubmittingExport(format);
    try {
      const res = await exportReportData(format, {
        export_scope: exportScope,
        exam_id: expExamId || null,
        department_id: expDeptId || null,
        course_offering_id: expOfferingId || null,
        ranking_run_id: expRunId || null,
      });
      toast({
        title: `${format.toUpperCase()} export queued`,
        description: `Job ${res.data.job_id} started.`,
      });
      startPollingJob(res.data);
    } catch (err) {
      toast({
        title: `Export ${format.toUpperCase()} failed`,
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setSubmittingExport(null);
    }
  };

  const handleSignedDownload = async (
    id: string,
    signedUrl: string,
    filename: string
  ) => {
    setDownloadingId(id);
    try {
      await downloadSignedReport(signedUrl, filename);
    } catch (err) {
      toast({
        title: "Download failed",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setDownloadingId(null);
    }
  };

  if (!canDownload) {
    return (
      <Alert variant="destructive" title="Access Denied">
        You do not have permission to generate or download reports.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Reports & Exports
          </h1>
          <p className="text-sm text-muted-foreground">
            Generate institutional ReportLab PDF documents and CSV/Excel datasets via private signed-URL storage.
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void loadHistoryAndJobs()}
        >
          <RefreshCw className="h-4 w-4" />
          Refresh History
        </Button>
      </div>

      {/* Live Async Job Poller Banner */}
      {activeJob && (
        <Card
          className={
            activeJob.status === "COMPLETED"
              ? "border-emerald-500/40 bg-emerald-500/5"
              : activeJob.status === "FAILED"
              ? "border-rose-500/40 bg-rose-500/5"
              : "border-primary/40 bg-primary/5"
          }
        >
          <CardContent className="flex flex-wrap items-center justify-between gap-4 pt-5">
            <div className="flex items-center gap-3">
              {activeJob.status === "COMPLETED" ? (
                <CheckCircle2 className="h-6 w-6 text-emerald-500" />
              ) : activeJob.status === "FAILED" ? (
                <XCircle className="h-6 w-6 text-rose-500" />
              ) : (
                <Loader2 className="h-6 w-6 animate-spin text-primary" />
              )}
              <div>
                <div className="flex items-center gap-2">
                  <p className="text-sm font-semibold text-foreground">
                    Async Job ({activeJob.job_type})
                  </p>
                  <Badge variant={getStatusBadgeTone(activeJob.status)}>
                    {activeJob.status}
                  </Badge>
                </div>
                <p className="text-xs text-muted-foreground">
                  {activeJob.status === "COMPLETED"
                    ? `Generated ${activeJob.filename || "file"} — ready via signed URL.`
                    : activeJob.status === "FAILED"
                    ? activeJob.error_message || "Job failed."
                    : "Polling background worker status..."}
                </p>
              </div>
            </div>

            {activeJob.status === "COMPLETED" && activeJob.signed_url && (
              <Button
                size="sm"
                loading={downloadingId === activeJob.job_id}
                onClick={() =>
                  void handleSignedDownload(
                    activeJob.job_id,
                    activeJob.signed_url!,
                    activeJob.filename || "report"
                  )
                }
              >
                <Download className="h-4 w-4" />
                Download {activeJob.filename || "Report"}
              </Button>
            )}
          </CardContent>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* PDF Generator Card */}
        <Card className={canGenerateAll ? "lg:col-span-7" : "lg:col-span-12"}>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <FileText className="h-5 w-5 text-primary" />
              ReportLab PDF Document Generator
            </CardTitle>
            <CardDescription>
              Choose one of the 6 institutional PDF templates and target filters.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleGeneratePdf} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label>PDF Template *</Label>
                  <Select
                    value={templateType}
                    onChange={(e) =>
                      setTemplateType(e.target.value as ReportTemplateType)
                    }
                  >
                    {availableTemplates.map((t) => (
                      <option key={t.value} value={t.value}>
                        {t.label}
                      </option>
                    ))}
                  </Select>
                  <p className="text-[11px] text-muted-foreground">
                    {
                      availableTemplates.find((t) => t.value === templateType)
                        ?.description
                    }
                  </p>
                </div>

                <div className="space-y-1.5">
                  <Label>Custom Report Title (Optional)</Label>
                  <Input
                    value={pdfTitle}
                    onChange={(e) => setPdfTitle(e.target.value)}
                    placeholder="Optional heading override"
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                {(templateType === "INDIVIDUAL_MARKSHEET" ||
                  templateType === "SEMESTER_TRANSCRIPT") && (
                  <div className="space-y-1.5">
                    <Label>Student *</Label>
                    {canGenerateAll ? (
                      <Select
                        value={pdfStudentId}
                        onChange={(e) => setPdfStudentId(e.target.value)}
                      >
                        <option value="">Select Student</option>
                        {students.map((s) => (
                          <option key={s.id} value={s.id}>
                            {s.roll_number} — {s.full_name}
                          </option>
                        ))}
                      </Select>
                    ) : user?.guardian_student_ids?.length ? (
                      <Select
                        value={pdfStudentId}
                        onChange={(e) => setPdfStudentId(e.target.value)}
                      >
                        {user.guardian_student_ids.map((sid) => (
                          <option key={sid} value={sid}>
                            Linked Student ({sid.slice(0, 8)}...)
                          </option>
                        ))}
                      </Select>
                    ) : (
                      <Input
                        value={pdfStudentId || user?.student_id || ""}
                        readOnly
                      />
                    )}
                  </div>
                )}

                {templateType !== "SEMESTER_TRANSCRIPT" && (
                  <div className="space-y-1.5">
                    <Label>Examination (Optional)</Label>
                    <Select
                      value={pdfExamId}
                      onChange={(e) => setPdfExamId(e.target.value)}
                    >
                      <option value="">Latest / All Exams</option>
                      {exams.map((ex) => (
                        <option key={ex.id} value={ex.id}>
                          {ex.exam_code} — {ex.name}
                        </option>
                      ))}
                    </Select>
                  </div>
                )}

                {canGenerateAll &&
                  [
                    "ACADEMIC_PERFORMANCE_REPORT",
                    "DEPARTMENT_SUMMARY",
                    "EXAM_STATISTICS",
                  ].includes(templateType) && (
                    <>
                      <div className="space-y-1.5">
                        <Label>Department</Label>
                        <Select
                          value={pdfDeptId}
                          onChange={(e) => setPdfDeptId(e.target.value)}
                        >
                          <option value="">All Departments</option>
                          {departments.map((d) => (
                            <option key={d.id} value={d.id}>
                              {d.code} — {d.name}
                            </option>
                          ))}
                        </Select>
                      </div>
                      <div className="space-y-1.5">
                        <Label>Program</Label>
                        <Select
                          value={pdfProgId}
                          onChange={(e) => setPdfProgId(e.target.value)}
                        >
                          <option value="">All Programs</option>
                          {programs.map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.code} — {p.name}
                            </option>
                          ))}
                        </Select>
                      </div>
                      <div className="space-y-1.5">
                        <Label>Academic Year</Label>
                        <Select
                          value={pdfAyId}
                          onChange={(e) => setPdfAyId(e.target.value)}
                        >
                          <option value="">All Academic Years</option>
                          {academicYears.map((ay) => (
                            <option key={ay.id} value={ay.id}>
                              {ay.name}
                            </option>
                          ))}
                        </Select>
                      </div>
                      <div className="space-y-1.5">
                        <Label>Semester</Label>
                        <Select
                          value={pdfSemId}
                          onChange={(e) => setPdfSemId(e.target.value)}
                        >
                          <option value="">All Semesters</option>
                          {semesters.map((s) => (
                            <option key={s.id} value={s.id}>
                              {s.name}
                            </option>
                          ))}
                        </Select>
                      </div>
                    </>
                  )}

                {canGenerateAll && templateType === "MERIT_LIST" && (
                  <div className="space-y-1.5">
                    <Label>Ranking Run (Optional)</Label>
                    <Select
                      value={pdfRunId}
                      onChange={(e) => setPdfRunId(e.target.value)}
                    >
                      <option value="">Latest Official Ranking Run</option>
                      {rankingRuns.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.scope_type} · {r.criteria} (
                          {r.is_official ? "Official" : "Preview"})
                        </option>
                      ))}
                    </Select>
                  </div>
                )}
              </div>

              <Button type="submit" loading={submittingPdf}>
                <FileText className="h-4 w-4" />
                Generate PDF Report
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* CSV / Excel Data Export Card */}
        {canGenerateAll && (
          <Card className="lg:col-span-5">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <FileSpreadsheet className="h-5 w-5 text-primary" />
                CSV & Excel Bulk Exports
              </CardTitle>
              <CardDescription>
                Export raw marks, calculated results, merit lists, or exam statistics.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-1.5">
                <Label>Export Scope</Label>
                <Select
                  value={exportScope}
                  onChange={(e) =>
                    setExportScope(e.target.value as ExportScopeType)
                  }
                >
                  {EXPORT_SCOPES.map((s) => (
                    <option key={s} value={s}>
                      {s.replace(/_/g, " ")}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label>Examination (Optional)</Label>
                <Select
                  value={expExamId}
                  onChange={(e) => setExpExamId(e.target.value)}
                >
                  <option value="">All Examinations</option>
                  {exams.map((ex) => (
                    <option key={ex.id} value={ex.id}>
                      {ex.exam_code} — {ex.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label>Department (Optional)</Label>
                <Select
                  value={expDeptId}
                  onChange={(e) => setExpDeptId(e.target.value)}
                >
                  <option value="">All Departments</option>
                  {departments.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.code} — {d.name}
                    </option>
                  ))}
                </Select>
              </div>
              {exportScope === "MARKS" && (
                <div className="space-y-1.5">
                  <Label>Course Offering (Optional)</Label>
                  <Select
                    value={expOfferingId}
                    onChange={(e) => setExpOfferingId(e.target.value)}
                  >
                    <option value="">All Offerings</option>
                    {offerings.map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.course_code} — {o.course_title}
                      </option>
                    ))}
                  </Select>
                </div>
              )}
              {exportScope === "MERIT_LIST" && (
                <div className="space-y-1.5">
                  <Label>Ranking Run (Optional)</Label>
                  <Select
                    value={expRunId}
                    onChange={(e) => setExpRunId(e.target.value)}
                  >
                    <option value="">Latest Official Run</option>
                    {rankingRuns.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.scope_type} · {r.criteria}
                      </option>
                    ))}
                  </Select>
                </div>
              )}

              <div className="flex flex-wrap gap-2 pt-2">
                <Button
                  variant="outline"
                  loading={submittingExport === "csv"}
                  onClick={() => void handleExport("csv")}
                >
                  <Download className="h-4 w-4" />
                  Export CSV
                </Button>
                <Button
                  loading={submittingExport === "xlsx"}
                  onClick={() => void handleExport("xlsx")}
                >
                  <FileSpreadsheet className="h-4 w-4" />
                  Export Excel (.xlsx)
                </Button>
              </div>
            </CardContent>
          </Card>
        )}
      </div>

      {/* Generated Reports History */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Generated Reports History</CardTitle>
          <CardDescription>
            Private storage artifacts accessible via short-lived HMAC signed URLs.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {loadingHistory ? (
            <div className="space-y-2">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : history.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
              No generated reports available yet. Use the generator above to create a PDF or spreadsheet export.
            </div>
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Filename</TableHead>
                    <TableHead>Type</TableHead>
                    <TableHead>Visibility</TableHead>
                    <TableHead>Size</TableHead>
                    <TableHead>Generated At</TableHead>
                    <TableHead className="text-right">Signed Download</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {history.map((item) => (
                    <TableRow key={item.id}>
                      <TableCell className="font-mono text-xs font-medium">
                        {item.original_filename}
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline">
                          {item.entity_type || item.mime_type}
                        </Badge>
                      </TableCell>
                      <TableCell>
                        <Badge variant="secondary">{item.visibility}</Badge>
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {formatBytes(item.size_bytes)}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {formatDateTime(item.created_at)}
                      </TableCell>
                      <TableCell className="text-right">
                        <Button
                          variant="outline"
                          size="sm"
                          loading={downloadingId === item.id}
                          onClick={() =>
                            void handleSignedDownload(
                              item.id,
                              item.signed_url,
                              item.original_filename
                            )
                          }
                        >
                          <Download className="h-3.5 w-3.5" />
                          Download
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>

              {historyMeta && historyMeta.total_pages > 1 && (
                <div className="mt-4 flex items-center justify-between border-t border-border pt-3 text-xs text-muted-foreground">
                  <span>
                    Page {historyMeta.page} of {historyMeta.total_pages} (
                    {historyMeta.total} files)
                  </span>
                  <div className="flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={historyMeta.page <= 1}
                      onClick={() => setHistoryPage((p) => Math.max(1, p - 1))}
                    >
                      Previous
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={historyMeta.page >= historyMeta.total_pages}
                      onClick={() => setHistoryPage((p) => p + 1)}
                    >
                      Next
                    </Button>
                  </div>
                </div>
              )}
            </>
          )}
        </CardContent>
      </Card>

      {/* Recent Async Jobs */}
      {jobs.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Clock className="h-4 w-4 text-primary" />
              Recent Async Jobs
            </CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Job Type</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>File</TableHead>
                  <TableHead>Created</TableHead>
                  <TableHead className="text-right">Action</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {jobs.map((job) => (
                  <TableRow key={job.id}>
                    <TableCell className="text-xs font-medium">
                      {job.job_type}
                    </TableCell>
                    <TableCell>
                      <Badge variant={getStatusBadgeTone(job.status)}>
                        {job.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="font-mono text-xs text-muted-foreground">
                      {job.filename || job.error_message || "—"}
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">
                      {formatDateTime(job.created_at)}
                    </TableCell>
                    <TableCell className="text-right">
                      {job.signed_url ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() =>
                            void handleSignedDownload(
                              job.id,
                              job.signed_url!,
                              job.filename || "report"
                            )
                          }
                        >
                          <Download className="h-3.5 w-3.5" />
                          Download
                        </Button>
                      ) : (
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => startPollingJob(job)}
                        >
                          Check Status
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

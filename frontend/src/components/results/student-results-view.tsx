"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Award,
  ChevronDown,
  ChevronUp,
  Download,
  FileCheck2,
  FileText,
  RefreshCw,
  Scale,
} from "lucide-react";
import { ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { formatDateTime, formatDecimal, getStatusBadgeTone } from "@/lib/formatters";
import {
  createRevaluationRequest,
  downloadSignedReport,
  generateReportPdf,
  getReportJob,
  getResultDetail,
  listResults,
  listRevaluations,
} from "@/lib/m7/api";
import type {
  ComponentBreakdownEntry,
  ResultItem,
  RevaluationRequestItem,
  RevaluationRequestType,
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
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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
import { Textarea } from "@/components/ui/textarea";

async function pollAndDownloadReport(
  jobId: string,
  fallbackName: string
): Promise<void> {
  for (let attempt = 0; attempt < 25; attempt++) {
    const res = await getReportJob(jobId);
    const job = res.data;
    if (job.status === "COMPLETED" && job.signed_url) {
      await downloadSignedReport(job.signed_url, job.filename || fallbackName);
      return;
    }
    if (job.status === "FAILED") {
      throw new Error(job.error_message || "Report generation failed.");
    }
    await new Promise((r) => setTimeout(r, 700));
  }
  throw new Error("Report generation timed out. Check Reports page for status.");
}

export function StudentResultsView() {
  const { hasPermission } = useAuth();
  const { toast } = useToast();

  const canDownloadReport = hasPermission("reports.download");
  const canRequestReval = hasPermission("revaluation.create");

  const [results, setResults] = useState<ResultItem[]>([]);
  const [expandedMap, setExpandedMap] = useState<Record<string, ResultItem>>({});
  const [revaluations, setRevaluations] = useState<RevaluationRequestItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [downloadingKey, setDownloadingKey] = useState<string | null>(null);

  // Revaluation modal
  const [revalOpen, setRevalOpen] = useState(false);
  const [revalResult, setRevalResult] = useState<ResultItem | null>(null);
  const [revalSubjectId, setRevalSubjectId] = useState("");
  const [revalType, setRevalType] = useState<RevaluationRequestType>("REVALUATION");
  const [revalReason, setRevalReason] = useState("");
  const [revalSaving, setRevalSaving] = useState(false);
  const [revalError, setRevalError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [resList, revList] = await Promise.allSettled([
        listResults({ page_size: 50 }),
        listRevaluations({ page_size: 50 }),
      ]);
      if (resList.status === "rejected") throw resList.reason;
      const items = resList.value.data || [];
      setResults(items);
      if (revList.status === "fulfilled") {
        setRevaluations(revList.value.data || []);
      }
      if (items.length > 0) {
        const firstDetail = await getResultDetail(items[0].id);
        setExpandedMap({ [items[0].id]: firstDetail.data });
      }
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load published results."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const toggleExpand = async (resultId: string) => {
    if (expandedMap[resultId]) {
      setExpandedMap((prev) => {
        const next = { ...prev };
        delete next[resultId];
        return next;
      });
      return;
    }
    try {
      const res = await getResultDetail(resultId);
      setExpandedMap((prev) => ({ ...prev, [resultId]: res.data }));
    } catch (err) {
      toast({
        title: "Unable to load subject breakdown",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    }
  };

  const handleDownloadMarksheet = async (result: ResultItem) => {
    const key = `ms-${result.id}`;
    setDownloadingKey(key);
    try {
      const jobRes = await generateReportPdf({
        template_type: "INDIVIDUAL_MARKSHEET",
        result_id: result.id,
        student_id: result.student_id,
        exam_id: result.exam_id,
      });
      await pollAndDownloadReport(
        jobRes.data.job_id,
        `marksheet_${result.roll_number || "student"}.pdf`
      );
      toast({ title: "Marksheet downloaded", variant: "success" });
    } catch (err) {
      toast({
        title: "Download failed",
        description: err instanceof Error ? err.message : "Failed to generate marksheet.",
        variant: "destructive",
      });
    } finally {
      setDownloadingKey(null);
    }
  };

  const handleDownloadTranscript = async (studentId: string) => {
    const key = `tr-${studentId}`;
    setDownloadingKey(key);
    try {
      const jobRes = await generateReportPdf({
        template_type: "SEMESTER_TRANSCRIPT",
        student_id: studentId,
      });
      await pollAndDownloadReport(jobRes.data.job_id, "semester_transcript.pdf");
      toast({ title: "Transcript downloaded", variant: "success" });
    } catch (err) {
      toast({
        title: "Download failed",
        description: err instanceof Error ? err.message : "Failed to generate transcript.",
        variant: "destructive",
      });
    } finally {
      setDownloadingKey(null);
    }
  };

  const openRevaluationModal = async (result: ResultItem) => {
    let detailed = expandedMap[result.id];
    if (!detailed) {
      try {
        const res = await getResultDetail(result.id);
        detailed = res.data;
        setExpandedMap((prev) => ({ ...prev, [result.id]: detailed }));
      } catch {
        detailed = result;
      }
    }
    setRevalResult(detailed);
    setRevalSubjectId(detailed.subjects?.[0]?.id || "");
    setRevalType("REVALUATION");
    setRevalReason("");
    setRevalError(null);
    setRevalOpen(true);
  };

  const handleSubmitRevaluation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!revalResult) return;
    setRevalError(null);
    if (revalReason.trim().length < 5) {
      setRevalError("Please provide a detailed reason (at least 5 characters).");
      return;
    }
    setRevalSaving(true);
    try {
      await createRevaluationRequest({
        result_id: revalResult.id,
        result_subject_id: revalSubjectId || null,
        request_type: revalType,
        reason: revalReason.trim(),
      });
      toast({ title: "Revaluation request submitted", variant: "success" });
      setRevalOpen(false);
      await loadData();
    } catch (err) {
      setRevalError(
        err instanceof ApiError ? err.message : "Failed to submit request."
      );
    } finally {
      setRevalSaving(false);
    }
  };

  const uniqueStudentId = results[0]?.student_id;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Published Academic Results
          </h1>
          <p className="text-sm text-muted-foreground">
            View official published grades, SGPA/CGPA, component breakdowns, download transcripts, or submit revaluation requests.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {canDownloadReport && uniqueStudentId && (
            <Button
              variant="outline"
              size="sm"
              loading={downloadingKey === `tr-${uniqueStudentId}`}
              onClick={() => void handleDownloadTranscript(uniqueStudentId)}
            >
              <FileText className="h-4 w-4" />
              Download Transcript
            </Button>
          )}
          <Button variant="outline" size="sm" onClick={() => void loadData()}>
            <RefreshCw className="h-4 w-4" />
            Refresh
          </Button>
        </div>
      </div>

      {error && (
        <Alert variant="destructive" title="Could not load results">
          {error}
        </Alert>
      )}

      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-36 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      ) : results.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-12 text-center">
            <Award className="h-10 w-10 text-muted-foreground" />
            <h3 className="mt-3 text-base font-semibold">
              No published results available yet
            </h3>
            <p className="mt-1 max-w-md text-xs text-muted-foreground">
              Your examination results will appear here automatically once the Examination Controller publishes them.
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          {results.map((res) => {
            const detailed = expandedMap[res.id];
            const isOpen = Boolean(detailed);
            return (
              <Card key={res.id}>
                <CardHeader className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <CardTitle className="text-lg">
                        {res.exam_name || res.exam_code}
                      </CardTitle>
                      <Badge variant={getStatusBadgeTone(res.result_status)}>
                        {res.result_status}
                      </Badge>
                      <Badge variant="outline">
                        Rev #{res.current_revision_no}
                      </Badge>
                    </div>
                    <CardDescription>
                      {res.student_name} ({res.roll_number}) ·{" "}
                      {res.academic_year_name} · {res.semester_name} ·{" "}
                      {res.program_code || res.program_name}
                    </CardDescription>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {canDownloadReport && (
                      <Button
                        variant="outline"
                        size="sm"
                        loading={downloadingKey === `ms-${res.id}`}
                        onClick={() => void handleDownloadMarksheet(res)}
                      >
                        <Download className="h-4 w-4" />
                        Marksheet PDF
                      </Button>
                    )}
                    {canRequestReval && (
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => void openRevaluationModal(res)}
                      >
                        <Scale className="h-4 w-4" />
                        Request Revaluation
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => void toggleExpand(res.id)}
                    >
                      {isOpen ? (
                        <>
                          <ChevronUp className="h-4 w-4" />
                          Hide Breakdown
                        </>
                      ) : (
                        <>
                          <ChevronDown className="h-4 w-4" />
                          View Breakdown
                        </>
                      )}
                    </Button>
                  </div>
                </CardHeader>

                <CardContent className="space-y-4">
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <p className="text-xs text-muted-foreground">SGPA</p>
                      <p className="text-xl font-bold">{formatDecimal(res.sgpa)}</p>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <p className="text-xs text-muted-foreground">CGPA</p>
                      <p className="text-xl font-bold">{formatDecimal(res.cgpa)}</p>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <p className="text-xs text-muted-foreground">Marks & %</p>
                      <p className="text-lg font-bold">
                        {formatDecimal(res.total_marks_obtained, 1)} /{" "}
                        {formatDecimal(res.max_total_marks, 1)}{" "}
                        <span className="text-sm font-normal text-muted-foreground">
                          ({formatDecimal(res.percentage)}%)
                        </span>
                      </p>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <p className="text-xs text-muted-foreground">Credits Earned</p>
                      <p className="text-lg font-bold">
                        {formatDecimal(res.credits_earned, 1)} /{" "}
                        {formatDecimal(res.credits_attempted, 1)}
                      </p>
                    </div>
                    <div className="rounded-lg border border-border bg-muted/30 p-3">
                      <p className="text-xs text-muted-foreground">Backlogs</p>
                      <p className="text-lg font-bold">{res.backlog_count}</p>
                    </div>
                  </div>

                  {isOpen && detailed?.subjects && (
                    <div className="space-y-3 border-t border-border pt-4">
                      <h4 className="text-sm font-semibold text-foreground">
                        Subject-wise & Component Breakdown
                      </h4>
                      <Table>
                        <TableHeader>
                          <TableRow>
                            <TableHead>Course</TableHead>
                            <TableHead>Components</TableHead>
                            <TableHead>Marks</TableHead>
                            <TableHead>Weighted %</TableHead>
                            <TableHead>Grade / GP</TableHead>
                            <TableHead>Credits</TableHead>
                            <TableHead>Status</TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {detailed.subjects.map((sub) => {
                            const comps = Array.isArray(sub.component_breakdown)
                              ? (sub.component_breakdown as ComponentBreakdownEntry[])
                              : [];
                            return (
                              <TableRow key={sub.id}>
                                <TableCell>
                                  <div className="font-medium">
                                    {sub.course_code}
                                  </div>
                                  <div className="text-xs text-muted-foreground">
                                    {sub.course_title}
                                  </div>
                                </TableCell>
                                <TableCell>
                                  {comps.length > 0 ? (
                                    <div className="flex flex-wrap gap-1">
                                      {comps.map((c, idx) => (
                                        <span
                                          key={idx}
                                          className="inline-flex items-center rounded border border-border bg-muted/40 px-1.5 py-0.5 text-[11px]"
                                        >
                                          {c.name || c.component_type}:{" "}
                                          {c.is_absent
                                            ? "AB"
                                            : `${c.marks_obtained ?? "—"}/${c.max_marks ?? ""}`}
                                        </span>
                                      ))}
                                    </div>
                                  ) : (
                                    <span className="text-xs text-muted-foreground">
                                      —
                                    </span>
                                  )}
                                </TableCell>
                                <TableCell className="font-mono text-xs">
                                  {formatDecimal(sub.raw_marks_obtained, 1)} /{" "}
                                  {formatDecimal(sub.raw_max_marks, 1)}
                                </TableCell>
                                <TableCell className="text-sm">
                                  {formatDecimal(sub.weighted_percentage)}%
                                </TableCell>
                                <TableCell>
                                  <span className="font-semibold">
                                    {sub.grade_letter}
                                  </span>{" "}
                                  <span className="text-xs text-muted-foreground">
                                    ({formatDecimal(sub.grade_point)})
                                  </span>
                                </TableCell>
                                <TableCell className="text-xs">
                                  {formatDecimal(sub.credits_earned, 1)} /{" "}
                                  {formatDecimal(sub.credits, 1)}
                                </TableCell>
                                <TableCell>
                                  <Badge
                                    variant={getStatusBadgeTone(sub.subject_status)}
                                  >
                                    {sub.subject_status}
                                  </Badge>
                                </TableCell>
                              </TableRow>
                            );
                          })}
                        </TableBody>
                      </Table>
                    </div>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {revaluations.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <FileCheck2 className="h-4 w-4 text-primary" />
              My Revaluation & Correction Requests
            </CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Submitted</TableHead>
                  <TableHead>Exam / Course</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Reason</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Reviewer Remarks</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {revaluations.map((rev) => (
                  <TableRow key={rev.id}>
                    <TableCell className="text-xs text-muted-foreground">
                      {formatDateTime(rev.created_at)}
                    </TableCell>
                    <TableCell className="text-xs">
                      <span className="font-medium">{rev.exam_code || "Exam"}</span>
                      {rev.course_code ? ` · ${rev.course_code}` : ""}
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline">{rev.request_type}</Badge>
                    </TableCell>
                    <TableCell className="max-w-xs truncate text-xs">
                      {rev.reason}
                    </TableCell>
                    <TableCell>
                      <Badge variant={getStatusBadgeTone(rev.status)}>
                        {rev.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="max-w-xs truncate text-xs text-muted-foreground">
                      {rev.reviewer_remarks || "—"}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      <Dialog open={revalOpen} onOpenChange={setRevalOpen}>
        <DialogContent onClose={() => setRevalOpen(false)}>
          <DialogHeader>
            <DialogTitle>Submit Revaluation / Correction Request</DialogTitle>
            <DialogDescription>
              {revalResult?.exam_name} ({revalResult?.exam_code})
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSubmitRevaluation} className="mt-4 space-y-4">
            {revalError && <Alert variant="destructive">{revalError}</Alert>}
            <div className="space-y-1.5">
              <Label>Request Type</Label>
              <Select
                value={revalType}
                onChange={(e) =>
                  setRevalType(e.target.value as RevaluationRequestType)
                }
              >
                <option value="REVALUATION">Revaluation (Re-checking)</option>
                <option value="RETOTALING">Retotaling</option>
                <option value="CORRECTION">Data / Mark Correction</option>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>Subject (Optional — leave blank for overall result)</Label>
              <Select
                value={revalSubjectId}
                onChange={(e) => setRevalSubjectId(e.target.value)}
              >
                <option value="">All / Overall Result</option>
                {(revalResult?.subjects || []).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.course_code} — {s.course_title} ({s.raw_marks_obtained}/
                    {s.raw_max_marks})
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>Reason *</Label>
              <Textarea
                rows={3}
                value={revalReason}
                onChange={(e) => setRevalReason(e.target.value)}
                placeholder="Describe the discrepancy or reason for revaluation..."
                required
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setRevalOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={revalSaving}>
                Submit Request
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

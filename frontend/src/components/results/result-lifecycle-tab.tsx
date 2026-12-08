"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Archive,
  Calculator,
  CalendarClock,
  CheckCircle2,
  Eye,
  FlaskConical,
  History,
  Lock,
  Plus,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Wrench,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { formatDateTime, formatDecimal, getStatusBadgeTone } from "@/lib/formatters";
import type { Department, PageMeta, Program } from "@/lib/types";
import {
  calculateResults,
  createPublication,
  getResultDetail,
  listExams,
  listGradeSchemes,
  listPublications,
  listResultRevisions,
  listResults,
  previewResults,
  processScheduledPublications,
  reviseResult,
  transitionResultLifecycle,
  updatePublication,
} from "@/lib/m7/api";
import type {
  ComponentBreakdownEntry,
  ExamItem,
  GradeSchemeItem,
  LifecycleStatus,
  ResultItem,
  ResultPreviewResponse,
  ResultPublicationItem,
  ResultRevisionItem,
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
import { Textarea } from "@/components/ui/textarea";

const LIFECYCLE_STAGES: LifecycleStatus[] = [
  "DRAFT",
  "SUBMITTED",
  "VERIFIED",
  "CALCULATED",
  "APPROVED",
  "PUBLISHED",
  "ARCHIVED",
];

function toDatetimeLocalValue(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours()
  )}:${pad(d.getMinutes())}`;
}

export function ResultLifecycleTab() {
  const { hasPermission, hasAnyPermission } = useAuth();
  const { toast } = useToast();

  const canPreview = hasPermission("results.preview");
  const canCalculate = hasPermission("results.calculate");
  const canSubmit = hasAnyPermission(
    "results.calculate",
    "marks.submit",
    "results.verify"
  );
  const canVerify = hasPermission("results.verify");
  const canApprove = hasPermission("results.approve");
  const canPublish = hasPermission("results.publish");
  const canArchive = hasAnyPermission("results.archive", "results.publish");
  const canRevise = hasPermission("results.revise");

  // Context refs
  const [exams, setExams] = useState<ExamItem[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [programs, setPrograms] = useState<Program[]>([]);
  const [schemes, setSchemes] = useState<GradeSchemeItem[]>([]);

  // Active filters
  const [examId, setExamId] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [programId, setProgramId] = useState("");
  const [gradeSchemeId, setGradeSchemeId] = useState("");

  // Publications & results
  const [publications, setPublications] = useState<ResultPublicationItem[]>([]);
  const [selectedPubId, setSelectedPubId] = useState("");
  const [results, setResults] = useState<ResultItem[]>([]);
  const [meta, setMeta] = useState<PageMeta | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Action states
  const [previewData, setPreviewData] = useState<ResultPreviewResponse | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [calculating, setCalculating] = useState(false);
  const [transitioning, setTransitioning] = useState<string | null>(null);
  const [processingScheduled, setProcessingScheduled] = useState(false);

  // Create Publication modal
  const [pubModalOpen, setPubModalOpen] = useState(false);
  const [pubTitle, setPubTitle] = useState("");
  const [pubScheduledAt, setPubScheduledAt] = useState("");
  const [pubNotes, setPubNotes] = useState("");
  const [pubSaving, setPubSaving] = useState(false);

  // Schedule Publish modal
  const [schedOpen, setSchedOpen] = useState(false);
  const [schedAt, setSchedAt] = useState("");
  const [schedNotes, setSchedNotes] = useState("");
  const [schedSaving, setSchedSaving] = useState(false);

  // Result Detail modal
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailResult, setDetailResult] = useState<ResultItem | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  // Post-Publication Revision modal
  const [reviseOpen, setReviseOpen] = useState(false);
  const [reviseTarget, setReviseTarget] = useState<ResultItem | null>(null);
  const [reviseSubjectId, setReviseSubjectId] = useState("");
  const [reviseComponentId, setReviseComponentId] = useState("");
  const [reviseMarks, setReviseMarks] = useState("");
  const [reviseAbsent, setReviseAbsent] = useState(false);
  const [reviseReason, setReviseReason] = useState("");
  const [reviseSaving, setReviseSaving] = useState(false);
  const [reviseError, setReviseError] = useState<string | null>(null);

  // Revision History drawer/modal
  const [histOpen, setHistOpen] = useState(false);
  const [histTarget, setHistTarget] = useState<ResultItem | null>(null);
  const [revisions, setRevisions] = useState<ResultRevisionItem[]>([]);
  const [histLoading, setHistLoading] = useState(false);

  const loadRefs = useCallback(async () => {
    const [exRes, dRes, pRes, gsRes] = await Promise.allSettled([
      listExams({ page_size: 100 }),
      apiFetch<Department[]>("/academic/departments", { params: { page_size: 200 } }),
      apiFetch<Program[]>("/academic/programs", { params: { page_size: 200 } }),
      listGradeSchemes({ is_active: true }),
    ]);
    if (exRes.status === "fulfilled") {
      const list = exRes.value.data || [];
      setExams(list);
      if (!examId && list.length > 0) setExamId(list[0].id);
    }
    if (dRes.status === "fulfilled") setDepartments(dRes.value.data || []);
    if (pRes.status === "fulfilled") setPrograms(pRes.value.data || []);
    if (gsRes.status === "fulfilled") setSchemes(gsRes.value.data || []);
  }, [examId]);

  useEffect(() => {
    void loadRefs();
  }, [loadRefs]);

  const loadPublicationsAndResults = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [pubRes, resList] = await Promise.allSettled([
        listPublications({
          exam_id: examId || undefined,
          department_id: departmentId || undefined,
          page_size: 50,
        }),
        listResults({
          exam_id: examId || undefined,
          department_id: departmentId || undefined,
          program_id: programId || undefined,
          page,
          page_size: 20,
        }),
      ]);
      if (pubRes.status === "fulfilled") {
        const pubs = pubRes.value.data || [];
        setPublications(pubs);
        setSelectedPubId((prev) =>
          prev && pubs.some((p) => p.id === prev) ? prev : pubs[0]?.id || ""
        );
      }
      if (resList.status === "rejected") throw resList.reason;
      setResults(resList.value.data || []);
      setMeta(resList.value.meta || null);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Failed to load results & publications."
      );
    } finally {
      setLoading(false);
    }
  }, [examId, departmentId, programId, page]);

  useEffect(() => {
    void loadPublicationsAndResults();
  }, [loadPublicationsAndResults]);

  const activePub = useMemo(
    () => publications.find((p) => p.id === selectedPubId) || null,
    [publications, selectedPubId]
  );

  const handlePreview = async () => {
    if (!examId) {
      toast({ title: "Select an exam first", variant: "warning" });
      return;
    }
    setPreviewing(true);
    try {
      const res = await previewResults({
        exam_id: examId,
        department_id: departmentId || null,
        program_id: programId || null,
        grade_scheme_id: gradeSchemeId || null,
      });
      setPreviewData(res.data);
      toast({
        title: "Simulation preview ready",
        description: `Computed preview for ${res.data.student_count} student(s) without persisting.`,
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Simulation failed",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setPreviewing(false);
    }
  };

  const handleCalculate = async () => {
    if (!examId) {
      toast({ title: "Select an exam first", variant: "warning" });
      return;
    }
    setCalculating(true);
    try {
      const res = await calculateResults({
        exam_id: examId,
        department_id: departmentId || null,
        program_id: programId || null,
        grade_scheme_id: gradeSchemeId || null,
        publication_id: selectedPubId || null,
      });
      setSelectedPubId(res.data.publication.id);
      setPreviewData(null);
      toast({
        title: "Results calculated",
        description: `Calculated ${res.data.calculated_count} student result(s).`,
        variant: "success",
      });
      await loadPublicationsAndResults();
    } catch (err) {
      toast({
        title: "Calculation failed",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setCalculating(false);
    }
  };

  const handleTransition = async (
    transition: "submit" | "verify" | "approve" | "publish" | "archive"
  ) => {
    setTransitioning(transition);
    try {
      await transitionResultLifecycle(transition, {
        publication_id: selectedPubId || null,
        exam_id: examId || null,
        department_id: departmentId || null,
        program_id: programId || null,
      });
      toast({
        title: `Lifecycle transitioned (${transition.toUpperCase()})`,
        variant: "success",
      });
      await loadPublicationsAndResults();
    } catch (err) {
      toast({
        title: `Cannot ${transition} publication`,
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setTransitioning(null);
    }
  };

  const handleCreatePublication = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!examId || !pubTitle.trim()) return;
    setPubSaving(true);
    try {
      const res = await createPublication({
        exam_id: examId,
        department_id: departmentId || null,
        program_id: programId || null,
        title: pubTitle.trim(),
        scheduled_publish_at: pubScheduledAt
          ? new Date(pubScheduledAt).toISOString()
          : null,
        notes: pubNotes.trim() || null,
      });
      setSelectedPubId(res.data.id);
      setPubModalOpen(false);
      toast({ title: "Result publication created", variant: "success" });
      await loadPublicationsAndResults();
    } catch (err) {
      toast({
        title: "Failed to create publication",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setPubSaving(false);
    }
  };

  const openScheduleModal = () => {
    if (!activePub) return;
    setSchedAt(toDatetimeLocalValue(activePub.scheduled_publish_at));
    setSchedNotes(activePub.notes || "");
    setSchedOpen(true);
  };

  const handleSaveSchedule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activePub) return;
    setSchedSaving(true);
    try {
      await updatePublication(activePub.id, {
        scheduled_publish_at: schedAt ? new Date(schedAt).toISOString() : null,
        notes: schedNotes.trim() || null,
      });
      toast({ title: "Publication schedule updated", variant: "success" });
      setSchedOpen(false);
      await loadPublicationsAndResults();
    } catch (err) {
      toast({
        title: "Failed to update schedule",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setSchedSaving(false);
    }
  };

  const handleProcessScheduled = async () => {
    setProcessingScheduled(true);
    try {
      const res = await processScheduledPublications();
      toast({
        title: "Scheduled publications processed",
        description: `Published ${res.data.processed_count} due publication(s).`,
        variant: "success",
      });
      await loadPublicationsAndResults();
    } catch (err) {
      toast({
        title: "Failed to process scheduled publications",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setProcessingScheduled(false);
    }
  };

  const openDetailModal = async (resultId: string) => {
    setDetailOpen(true);
    setDetailLoading(true);
    setDetailResult(null);
    try {
      const res = await getResultDetail(resultId);
      setDetailResult(res.data);
    } catch (err) {
      toast({
        title: "Failed to load result detail",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
      setDetailOpen(false);
    } finally {
      setDetailLoading(false);
    }
  };

  const openReviseModal = async (resRow: ResultItem) => {
    setReviseError(null);
    setReviseReason("");
    setReviseMarks("");
    setReviseAbsent(false);
    setReviseOpen(true);
    try {
      const res = await getResultDetail(resRow.id);
      const detail = res.data;
      setReviseTarget(detail);
      const firstSub = detail.subjects?.[0];
      setReviseSubjectId(firstSub?.id || "");
      const comps = Array.isArray(firstSub?.component_breakdown)
        ? (firstSub.component_breakdown as ComponentBreakdownEntry[])
        : [];
      setReviseComponentId(comps[0]?.component_id || "");
    } catch (err) {
      setReviseError(
        err instanceof ApiError ? err.message : "Unable to load result subjects."
      );
    }
  };

  const handleReviseSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reviseTarget) return;
    setReviseError(null);
    if (reviseReason.trim().length < 5) {
      setReviseError("Revision reason must be at least 5 characters.");
      return;
    }
    if (!reviseSubjectId) {
      setReviseError("Select a subject.");
      return;
    }
    if (!reviseAbsent && reviseMarks.trim() === "") {
      setReviseError("Enter revised component marks or check Absent.");
      return;
    }
    setReviseSaving(true);
    try {
      const res = await reviseResult(reviseTarget.id, {
        reason: reviseReason.trim(),
        mark_updates: [
          {
            result_subject_id: reviseSubjectId,
            exam_component_id: reviseComponentId || null,
            marks_obtained: reviseAbsent ? null : Number(reviseMarks),
            is_absent: reviseAbsent,
            remarks: "Post-publication revision",
          },
        ],
      });
      toast({
        title: "Published result revised",
        description: `Revision #${res.data.revision.revision_no} recorded auditable snapshot.`,
        variant: "success",
      });
      setReviseOpen(false);
      await loadPublicationsAndResults();
    } catch (err) {
      setReviseError(
        err instanceof ApiError ? err.message : "Failed to revise published result."
      );
    } finally {
      setReviseSaving(false);
    }
  };

  const openHistoryModal = async (resRow: ResultItem) => {
    setHistTarget(resRow);
    setHistOpen(true);
    setHistLoading(true);
    try {
      const res = await listResultRevisions(resRow.id);
      setRevisions(res.data || []);
    } catch (err) {
      toast({
        title: "Unable to load revision history",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
      setRevisions([]);
    } finally {
      setHistLoading(false);
    }
  };

  const currentStageIndex = activePub
    ? LIFECYCLE_STAGES.indexOf(activePub.lifecycle_status)
    : -1;

  const selectedReviseSubj = reviseTarget?.subjects?.find(
    (s) => s.id === reviseSubjectId
  );
  const reviseComps = Array.isArray(selectedReviseSubj?.component_breakdown)
    ? (selectedReviseSubj.component_breakdown as ComponentBreakdownEntry[])
    : [];

  return (
    <div className="space-y-6">
      {/* Scope & Actions Card */}
      <Card>
        <CardHeader className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <CardTitle>Result Calculation, Simulation & Publication Lifecycle</CardTitle>
            <CardDescription>
              Run dry-run simulations, calculate deterministic SGPA/CGPA, transition publications through approval, and schedule releases.
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {canPreview && (
              <Button
                variant="outline"
                size="sm"
                loading={previewing}
                disabled={!examId}
                onClick={() => void handlePreview()}
              >
                <FlaskConical className="h-4 w-4" />
                Simulation Preview
              </Button>
            )}
            {canCalculate && (
              <Button
                size="sm"
                loading={calculating}
                disabled={!examId}
                onClick={() => void handleCalculate()}
              >
                <Calculator className="h-4 w-4" />
                Calculate Results
              </Button>
            )}
            {canPublish && (
              <Button
                variant="outline"
                size="sm"
                loading={processingScheduled}
                onClick={() => void handleProcessScheduled()}
              >
                <CalendarClock className="h-4 w-4" />
                Process Scheduled
              </Button>
            )}
            <Button
              variant="outline"
              size="sm"
              onClick={() => void loadPublicationsAndResults()}
            >
              <RefreshCw className="h-4 w-4" />
            </Button>
          </div>
        </CardHeader>
        <CardContent className="grid gap-3 md:grid-cols-4">
          <div className="space-y-1">
            <Label className="text-xs">Examination</Label>
            <Select
              value={examId}
              onChange={(e) => {
                setExamId(e.target.value);
                setPreviewData(null);
                setPage(1);
              }}
            >
              <option value="">All Examinations</option>
              {exams.map((ex) => (
                <option key={ex.id} value={ex.id}>
                  {ex.exam_code} — {ex.name}
                </option>
              ))}
            </Select>
          </div>
          <div className="space-y-1">
            <Label className="text-xs">Department</Label>
            <Select
              value={departmentId}
              onChange={(e) => {
                setDepartmentId(e.target.value);
                setProgramId("");
                setPage(1);
              }}
            >
              <option value="">All Departments</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.code} — {d.name}
                </option>
              ))}
            </Select>
          </div>
          <div className="space-y-1">
            <Label className="text-xs">Program</Label>
            <Select
              value={programId}
              onChange={(e) => {
                setProgramId(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Programs</option>
              {(departmentId
                ? programs.filter((p) => p.department_id === departmentId)
                : programs
              ).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.code} — {p.name}
                </option>
              ))}
            </Select>
          </div>
          <div className="space-y-1">
            <Label className="text-xs">Grade Scheme (Calc/Preview)</Label>
            <Select
              value={gradeSchemeId}
              onChange={(e) => setGradeSchemeId(e.target.value)}
            >
              <option value="">Auto-resolve (Program/Default)</option>
              {schemes.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code} — {s.name} (v{s.version})
                </option>
              ))}
            </Select>
          </div>
        </CardContent>
      </Card>

      {/* Publication Stepper Card */}
      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle className="text-base">Publication Lifecycle & Scheduling</CardTitle>
            <CardDescription>
              {activePub
                ? `${activePub.title} — Current Stage: ${activePub.lifecycle_status}`
                : "Select or create a result publication batch."}
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Select
              aria-label="Select result publication"
              value={selectedPubId}
              onChange={(e) => setSelectedPubId(e.target.value)}
              className="w-64"
            >
              <option value="">Select Publication</option>
              {publications.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title} ({p.lifecycle_status})
                </option>
              ))}
            </Select>
            {canCalculate && (
              <Button
                variant="outline"
                size="sm"
                disabled={!examId}
                onClick={() => {
                  const ex = exams.find((x) => x.id === examId);
                  setPubTitle(ex ? `${ex.name} Results` : "Examination Results");
                  setPubScheduledAt("");
                  setPubNotes("");
                  setPubModalOpen(true);
                }}
              >
                <Plus className="h-4 w-4" />
                New Publication
              </Button>
            )}
            {canPublish && activePub && !["PUBLISHED", "ARCHIVED"].includes(activePub.lifecycle_status) && (
              <Button variant="outline" size="sm" onClick={openScheduleModal}>
                <CalendarClock className="h-4 w-4" />
                Schedule Publish
              </Button>
            )}
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          {/* 7-stage stepper */}
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
            {LIFECYCLE_STAGES.map((stage, idx) => {
              const reached = currentStageIndex >= idx;
              const isCurrent = activePub?.lifecycle_status === stage;
              return (
                <div
                  key={stage}
                  className={`rounded-lg border px-2.5 py-2 text-center text-xs font-medium ${
                    isCurrent
                      ? "border-primary bg-primary/10 text-primary"
                      : reached
                      ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                      : "border-border bg-muted/30 text-muted-foreground"
                  }`}
                >
                  <div className="text-[10px] opacity-70">Step {idx + 1}</div>
                  <div>{stage}</div>
                </div>
              );
            })}
          </div>

          {activePub?.scheduled_publish_at && (
            <p className="text-xs text-muted-foreground">
              Scheduled release timestamp:{" "}
              <strong className="text-foreground">
                {formatDateTime(activePub.scheduled_publish_at)}
              </strong>
              {activePub.published_at &&
                ` · Published at ${formatDateTime(activePub.published_at)}`}
            </p>
          )}

          {/* Lifecycle Transition Buttons */}
          <div className="flex flex-wrap items-center gap-2 border-t border-border pt-3">
            {canSubmit && (
              <Button
                variant="outline"
                size="sm"
                loading={transitioning === "submit"}
                disabled={!examId}
                onClick={() => void handleTransition("submit")}
              >
                <Send className="h-3.5 w-3.5" />
                Submit
              </Button>
            )}
            {canVerify && (
              <Button
                variant="outline"
                size="sm"
                loading={transitioning === "verify"}
                disabled={!examId}
                onClick={() => void handleTransition("verify")}
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                Verify
              </Button>
            )}
            {canApprove && (
              <Button
                variant="outline"
                size="sm"
                loading={transitioning === "approve"}
                disabled={!activePub || activePub.lifecycle_status !== "CALCULATED"}
                onClick={() => void handleTransition("approve")}
              >
                <Lock className="h-3.5 w-3.5" />
                Approve & Lock
              </Button>
            )}
            {canPublish && (
              <Button
                size="sm"
                loading={transitioning === "publish"}
                disabled={!activePub || activePub.lifecycle_status !== "APPROVED"}
                onClick={() => void handleTransition("publish")}
              >
                <Sparkles className="h-3.5 w-3.5" />
                Publish Results
              </Button>
            )}
            {canArchive && (
              <Button
                variant="secondary"
                size="sm"
                loading={transitioning === "archive"}
                disabled={!activePub || activePub.lifecycle_status !== "PUBLISHED"}
                onClick={() => void handleTransition("archive")}
              >
                <Archive className="h-3.5 w-3.5" />
                Archive
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Simulation Preview Table */}
      {previewData && (
        <Card className="border-amber-500/40">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <FlaskConical className="h-4 w-4 text-amber-500" />
                Simulation Preview ({previewData.exam_code}) — Not Persisted
              </CardTitle>
              <CardDescription>
                {previewData.student_count} student(s) evaluated · Calc v
                {previewData.calculation_version} · Scheme v
                {previewData.grading_scheme_version}
              </CardDescription>
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setPreviewData(null)}
            >
              Dismiss Preview
            </Button>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Student</TableHead>
                  <TableHead>Marks</TableHead>
                  <TableHead>%</TableHead>
                  <TableHead>SGPA</TableHead>
                  <TableHead>CGPA</TableHead>
                  <TableHead>Credits</TableHead>
                  <TableHead>Backlogs</TableHead>
                  <TableHead>Simulated Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {previewData.results.map((r) => (
                  <TableRow key={r.student_id}>
                    <TableCell>
                      <div className="font-medium">{r.student_name}</div>
                      <div className="font-mono text-xs text-muted-foreground">
                        {r.roll_number}
                      </div>
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      {r.total_marks_obtained} / {r.max_total_marks}
                    </TableCell>
                    <TableCell>{formatDecimal(r.percentage)}%</TableCell>
                    <TableCell className="font-semibold">
                      {formatDecimal(r.sgpa)}
                    </TableCell>
                    <TableCell>{formatDecimal(r.cgpa)}</TableCell>
                    <TableCell className="text-xs">
                      {r.credits_earned} / {r.credits_attempted}
                    </TableCell>
                    <TableCell>{r.backlog_count}</TableCell>
                    <TableCell>
                      <Badge variant={getStatusBadgeTone(r.result_status)}>
                        {r.result_status}
                      </Badge>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      {/* Calculated / Published Results Table */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Student Results</CardTitle>
          <CardDescription>
            Inspect subject breakdowns, apply auditable post-publication revisions, or view historical revision snapshots.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {error && (
            <Alert variant="destructive" className="mb-4">
              {error}
            </Alert>
          )}
          {loading ? (
            <div className="space-y-2">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : results.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
              No calculated results found for the selected filter.
            </div>
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Student</TableHead>
                    <TableHead>Exam / Dept</TableHead>
                    <TableHead>Marks</TableHead>
                    <TableHead>%</TableHead>
                    <TableHead>SGPA / CGPA</TableHead>
                    <TableHead>Result</TableHead>
                    <TableHead>Lifecycle</TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {results.map((r) => (
                    <TableRow key={r.id}>
                      <TableCell>
                        <div className="font-medium">{r.student_name}</div>
                        <div className="font-mono text-xs text-muted-foreground">
                          {r.roll_number}
                        </div>
                      </TableCell>
                      <TableCell className="text-xs">
                        <div className="font-medium">{r.exam_code}</div>
                        <div className="text-muted-foreground">
                          {r.department_code} · {r.program_code}
                        </div>
                      </TableCell>
                      <TableCell className="font-mono text-xs">
                        {formatDecimal(r.total_marks_obtained, 1)} /{" "}
                        {formatDecimal(r.max_total_marks, 1)}
                      </TableCell>
                      <TableCell>{formatDecimal(r.percentage)}%</TableCell>
                      <TableCell>
                        <span className="font-semibold">
                          {formatDecimal(r.sgpa)}
                        </span>{" "}
                        <span className="text-xs text-muted-foreground">
                          / {formatDecimal(r.cgpa)}
                        </span>
                      </TableCell>
                      <TableCell>
                        <Badge variant={getStatusBadgeTone(r.result_status)}>
                          {r.result_status}
                        </Badge>
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center gap-1">
                          <Badge variant={getStatusBadgeTone(r.lifecycle_status)}>
                            {r.lifecycle_status}
                          </Badge>
                          <span className="text-[11px] text-muted-foreground">
                            v{r.current_revision_no}
                          </span>
                        </div>
                      </TableCell>
                      <TableCell className="text-right">
                        <div className="inline-flex items-center justify-end gap-1">
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => void openDetailModal(r.id)}
                          >
                            <Eye className="h-3.5 w-3.5" />
                            Inspect
                          </Button>
                          {canRevise && r.is_published && (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => void openReviseModal(r)}
                            >
                              <Wrench className="h-3.5 w-3.5" />
                              Revise
                            </Button>
                          )}
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => void openHistoryModal(r)}
                          >
                            <History className="h-3.5 w-3.5" />
                            Revisions
                          </Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>

              {meta && meta.total_pages > 1 && (
                <div className="mt-4 flex items-center justify-between border-t border-border pt-3 text-xs text-muted-foreground">
                  <span>
                    Page {meta.page} of {meta.total_pages} ({meta.total} results)
                  </span>
                  <div className="flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={meta.page <= 1}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                    >
                      Previous
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={meta.page >= meta.total_pages}
                      onClick={() => setPage((p) => p + 1)}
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

      {/* Create Publication Modal */}
      <Dialog open={pubModalOpen} onOpenChange={setPubModalOpen}>
        <DialogContent onClose={() => setPubModalOpen(false)}>
          <DialogHeader>
            <DialogTitle>Create Result Publication Batch</DialogTitle>
            <DialogDescription>
              Track approval, optional scheduled release timestamp, and publication state.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreatePublication} className="mt-4 space-y-4">
            <div className="space-y-1.5">
              <Label>Title *</Label>
              <Input
                value={pubTitle}
                onChange={(e) => setPubTitle(e.target.value)}
                required
              />
            </div>
            <div className="space-y-1.5">
              <Label>Scheduled Publish Timestamp (Optional)</Label>
              <Input
                type="datetime-local"
                value={pubScheduledAt}
                onChange={(e) => setPubScheduledAt(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label>Notes</Label>
              <Textarea
                rows={2}
                value={pubNotes}
                onChange={(e) => setPubNotes(e.target.value)}
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setPubModalOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={pubSaving}>
                Create Publication
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Schedule Publish Modal */}
      <Dialog open={schedOpen} onOpenChange={setSchedOpen}>
        <DialogContent onClose={() => setSchedOpen(false)}>
          <DialogHeader>
            <DialogTitle>Schedule Controlled Publication</DialogTitle>
            <DialogDescription>
              Set a future or due release timestamp on {activePub?.title}.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSaveSchedule} className="mt-4 space-y-4">
            <div className="space-y-1.5">
              <Label>Scheduled Publish At</Label>
              <Input
                type="datetime-local"
                value={schedAt}
                onChange={(e) => setSchedAt(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label>Release Notes</Label>
              <Textarea
                rows={2}
                value={schedNotes}
                onChange={(e) => setSchedNotes(e.target.value)}
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setSchedOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={schedSaving}>
                Save Schedule
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Result Detail Modal */}
      <Dialog open={detailOpen} onOpenChange={setDetailOpen}>
        <DialogContent className="max-w-3xl" onClose={() => setDetailOpen(false)}>
          <DialogHeader>
            <DialogTitle>
              Result Detail — {detailResult?.student_name || "Loading..."}
            </DialogTitle>
            <DialogDescription>
              {detailResult
                ? `${detailResult.roll_number} · ${detailResult.exam_name} · SGPA ${detailResult.sgpa} · CGPA ${detailResult.cgpa}`
                : "Fetching subject breakdown"}
            </DialogDescription>
          </DialogHeader>
          {detailLoading ? (
            <Skeleton className="mt-4 h-48 w-full" />
          ) : detailResult?.subjects ? (
            <div className="mt-4 space-y-3">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Course</TableHead>
                    <TableHead>Marks</TableHead>
                    <TableHead>Weighted %</TableHead>
                    <TableHead>Grade / GP</TableHead>
                    <TableHead>Credits</TableHead>
                    <TableHead>Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {detailResult.subjects.map((s) => (
                    <TableRow key={s.id}>
                      <TableCell className="text-xs">
                        <div className="font-medium">{s.course_code}</div>
                        <div className="text-muted-foreground">
                          {s.course_title}
                        </div>
                      </TableCell>
                      <TableCell className="font-mono text-xs">
                        {s.raw_marks_obtained} / {s.raw_max_marks}
                      </TableCell>
                      <TableCell>{formatDecimal(s.weighted_percentage)}%</TableCell>
                      <TableCell>
                        {s.grade_letter} ({s.grade_point})
                      </TableCell>
                      <TableCell className="text-xs">
                        {s.credits_earned} / {s.credits}
                      </TableCell>
                      <TableCell>
                        <Badge variant={getStatusBadgeTone(s.subject_status)}>
                          {s.subject_status}
                        </Badge>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          ) : null}
        </DialogContent>
      </Dialog>

      {/* Post-Publication Revision Modal */}
      <Dialog open={reviseOpen} onOpenChange={setReviseOpen}>
        <DialogContent onClose={() => setReviseOpen(false)}>
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <ShieldCheck className="h-5 w-5 text-amber-500" />
              Post-Publication Result Revision
            </DialogTitle>
            <DialogDescription>
              Published results are immutable to silent edits. This creates an auditable revision snapshot.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleReviseSubmit} className="mt-4 space-y-4">
            {reviseError && <Alert variant="destructive">{reviseError}</Alert>}
            <div className="space-y-1.5">
              <Label>Subject *</Label>
              <Select
                value={reviseSubjectId}
                onChange={(e) => {
                  const sid = e.target.value;
                  setReviseSubjectId(sid);
                  const subj = reviseTarget?.subjects?.find((s) => s.id === sid);
                  const comps = Array.isArray(subj?.component_breakdown)
                    ? (subj.component_breakdown as ComponentBreakdownEntry[])
                    : [];
                  setReviseComponentId(comps[0]?.component_id || "");
                }}
                required
              >
                <option value="">Select Subject</option>
                {(reviseTarget?.subjects || []).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.course_code} — {s.course_title} ({s.raw_marks_obtained}/
                    {s.raw_max_marks})
                  </option>
                ))}
              </Select>
            </div>
            {reviseComps.length > 0 && (
              <div className="space-y-1.5">
                <Label>Exam Component</Label>
                <Select
                  value={reviseComponentId}
                  onChange={(e) => setReviseComponentId(e.target.value)}
                >
                  {reviseComps.map((c, idx) => (
                    <option key={c.component_id || idx} value={c.component_id || ""}>
                      {c.name || c.component_type} ({c.marks_obtained ?? "AB"}/
                      {c.max_marks})
                    </option>
                  ))}
                </Select>
              </div>
            )}
            <div className="flex items-center gap-2">
              <input
                id="revise-absent"
                type="checkbox"
                checked={reviseAbsent}
                onChange={(e) => {
                  setReviseAbsent(e.target.checked);
                  if (e.target.checked) setReviseMarks("");
                }}
              />
              <Label htmlFor="revise-absent">Mark Absent</Label>
            </div>
            <div className="space-y-1.5">
              <Label>Revised Component Marks *</Label>
              <Input
                type="number"
                step="0.5"
                min={0}
                disabled={reviseAbsent}
                value={reviseAbsent ? "" : reviseMarks}
                onChange={(e) => setReviseMarks(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label>Mandatory Revision Reason *</Label>
              <Textarea
                rows={3}
                value={reviseReason}
                onChange={(e) => setReviseReason(e.target.value)}
                placeholder="Explain the authorized post-publication correction..."
                required
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setReviseOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={reviseSaving}>
                Commit Auditable Revision
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Revision History Modal */}
      <Dialog open={histOpen} onOpenChange={setHistOpen}>
        <DialogContent className="max-w-3xl" onClose={() => setHistOpen(false)}>
          <DialogHeader>
            <DialogTitle>
              Revision History — {histTarget?.student_name} ({histTarget?.roll_number})
            </DialogTitle>
            <DialogDescription>
              Immutable snapshots of all post-publication revisions.
            </DialogDescription>
          </DialogHeader>
          {histLoading ? (
            <Skeleton className="mt-4 h-40 w-full" />
          ) : revisions.length === 0 ? (
            <div className="mt-4 rounded-lg border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
              No post-publication revisions recorded for this result.
            </div>
          ) : (
            <div className="mt-4 space-y-3">
              {revisions.map((rev) => (
                <div
                  key={rev.id}
                  className="rounded-lg border border-border bg-muted/20 p-4 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <Badge variant="default">Revision #{rev.revision_no}</Badge>
                    <span className="text-muted-foreground">
                      {formatDateTime(rev.changed_at)}
                    </span>
                  </div>
                  <p className="mt-2 font-medium text-foreground">
                    Reason: {rev.reason}
                  </p>
                  <div className="mt-3 grid gap-3 sm:grid-cols-2">
                    <div className="rounded border border-border bg-background p-2.5">
                      <p className="font-semibold text-muted-foreground">
                        Previous Snapshot
                      </p>
                      <p className="mt-1">
                        Total: {String(rev.previous_snapshot.total_marks_obtained ?? "—")} /{" "}
                        {String(rev.previous_snapshot.max_total_marks ?? "—")} · SGPA:{" "}
                        {String(rev.previous_snapshot.sgpa ?? "—")} · Status:{" "}
                        {String(rev.previous_snapshot.result_status ?? "—")}
                      </p>
                    </div>
                    <div className="rounded border border-emerald-500/30 bg-emerald-500/5 p-2.5">
                      <p className="font-semibold text-emerald-700 dark:text-emerald-300">
                        New Snapshot
                      </p>
                      <p className="mt-1">
                        Total: {String(rev.new_snapshot.total_marks_obtained ?? "—")} /{" "}
                        {String(rev.new_snapshot.max_total_marks ?? "—")} · SGPA:{" "}
                        {String(rev.new_snapshot.sgpa ?? "—")} · Status:{" "}
                        {String(rev.new_snapshot.result_status ?? "—")}
                      </p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

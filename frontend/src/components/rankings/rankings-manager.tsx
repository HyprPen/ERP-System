"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Award,
  Crown,
  Eye,
  Medal,
  Play,
  RefreshCw,
  Trophy,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { formatDateTime, formatDecimal, getStatusBadgeTone } from "@/lib/formatters";
import type {
  AcademicYear,
  Batch,
  Course,
  Department,
  PageMeta,
  Program,
  Section,
  Semester,
} from "@/lib/types";
import {
  computeRanking,
  getRankingRun,
  getToppers,
  listExams,
  listRankingRuns,
} from "@/lib/m7/api";
import type {
  ExamItem,
  RankingCriteria,
  RankingEntryItem,
  RankingRunItem,
  RankingScopeType,
  TieBreakPolicy,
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
import { Switch } from "@/components/ui/switch";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

const SCOPE_TYPES: RankingScopeType[] = [
  "OVERALL_SEMESTER",
  "DEPARTMENT",
  "PROGRAM_CLASS",
  "SECTION",
  "SUBJECT",
  "BATCH",
  "EXAM",
  "HISTORICAL",
];

const CRITERIA_TYPES: RankingCriteria[] = [
  "SGPA",
  "CGPA",
  "PERCENTAGE",
  "TOTAL_MARKS",
  "SUBJECT_MARKS",
];

const TIE_POLICIES: TieBreakPolicy[] = [
  "COMPETITION",
  "DENSE",
  "SECONDARY_PERCENTAGE",
];

export function RankingsManager() {
  const { hasPermission, hasAnyPermission } = useAuth();
  const { toast } = useToast();

  const canRead = hasAnyPermission(
    "rankings.read",
    "rankings.preview",
    "rankings.compute"
  );
  const canComputeOfficial = hasPermission("rankings.compute");
  const canPreview = hasPermission("rankings.preview");

  // References
  const [academicYears, setAcademicYears] = useState<AcademicYear[]>([]);
  const [semesters, setSemesters] = useState<Semester[]>([]);
  const [exams, setExams] = useState<ExamItem[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [programs, setPrograms] = useState<Program[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [sections, setSections] = useState<Section[]>([]);
  const [courses, setCourses] = useState<Course[]>([]);

  // Compute / Filter configuration
  const [academicYearId, setAcademicYearId] = useState("");
  const [semesterId, setSemesterId] = useState("");
  const [examId, setExamId] = useState("");
  const [scopeType, setScopeType] = useState<RankingScopeType>("OVERALL_SEMESTER");
  const [scopeId, setScopeId] = useState("");
  const [criteria, setCriteria] = useState<RankingCriteria>("SGPA");
  const [tiePolicy, setTiePolicy] = useState<TieBreakPolicy>("COMPETITION");
  const [isPreview, setIsPreview] = useState(!canComputeOfficial && canPreview);
  const [limit, setLimit] = useState("100");
  const [computing, setComputing] = useState(false);

  // Active Merit List & Saved Runs
  const [activeRun, setActiveRun] = useState<RankingRunItem | null>(null);
  const [runs, setRuns] = useState<RankingRunItem[]>([]);
  const [runsMeta, setRunsMeta] = useState<PageMeta | null>(null);
  const [runsPage, setRunsPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadRefs = useCallback(async () => {
    const [ayRes, semRes, exRes, dRes, pRes, bRes, secRes, cRes] =
      await Promise.allSettled([
        apiFetch<AcademicYear[]>("/academic/academic-years", { params: { page_size: 100 } }),
        apiFetch<Semester[]>("/academic/semesters", { params: { page_size: 200 } }),
        listExams({ page_size: 100 }),
        apiFetch<Department[]>("/academic/departments", { params: { page_size: 200 } }),
        apiFetch<Program[]>("/academic/programs", { params: { page_size: 200 } }),
        apiFetch<Batch[]>("/academic/batches", { params: { page_size: 200 } }),
        apiFetch<Section[]>("/academic/sections", { params: { page_size: 200 } }),
        apiFetch<Course[]>("/academic/courses", { params: { page_size: 200 } }),
      ]);
    if (ayRes.status === "fulfilled") {
      const ays = ayRes.value.data || [];
      setAcademicYears(ays);
      if (!academicYearId && ays.length > 0) {
        const curr = ays.find((a) => a.is_current) || ays[0];
        setAcademicYearId(curr.id);
      }
    }
    if (semRes.status === "fulfilled") setSemesters(semRes.value.data || []);
    if (exRes.status === "fulfilled") setExams(exRes.value.data || []);
    if (dRes.status === "fulfilled") setDepartments(dRes.value.data || []);
    if (pRes.status === "fulfilled") setPrograms(pRes.value.data || []);
    if (bRes.status === "fulfilled") setBatches(bRes.value.data || []);
    if (secRes.status === "fulfilled") setSections(secRes.value.data || []);
    if (cRes.status === "fulfilled") setCourses(cRes.value.data || []);
  }, [academicYearId]);

  useEffect(() => {
    if (canRead) void loadRefs();
  }, [canRead, loadRefs]);

  const loadRunsAndToppers = useCallback(
    async (options?: { preserveActiveRun?: boolean }) => {
      const preserveActiveRun = options?.preserveActiveRun ?? false;
      setLoading(true);
      setError(null);
      try {
        const [runsRes, toppersRes] = await Promise.allSettled([
          listRankingRuns({ page: runsPage, page_size: 10 }),
          getToppers({ limit: 50 }),
        ]);
        const savedRuns =
          runsRes.status === "fulfilled" ? runsRes.value.data || [] : [];
        if (runsRes.status === "fulfilled") {
          setRuns(savedRuns);
          setRunsMeta(runsRes.value.meta || null);
        }

        if (preserveActiveRun) {
          return;
        }

        const topperRun =
          toppersRes.status === "fulfilled" ? toppersRes.value.data?.run : null;
        const toppers =
          toppersRes.status === "fulfilled"
            ? toppersRes.value.data?.toppers || []
            : [];

        if (topperRun && toppers.length > 0) {
          setActiveRun({
            ...topperRun,
            entries: toppers,
          });
        } else if (savedRuns.length > 0) {
          const preferredRun =
            savedRuns.find((r) => r.is_official && !r.is_preview) || savedRuns[0];
          const full = await getRankingRun(preferredRun.id);
          setActiveRun(full.data);
        } else if (topperRun) {
          setActiveRun({
            ...topperRun,
            entries: toppers,
          });
        } else {
          setActiveRun(null);
        }
      } catch (err) {
        setError(
          err instanceof ApiError ? err.message : "Failed to load rankings."
        );
      } finally {
        setLoading(false);
      }
    },
    [runsPage]
  );

  useEffect(() => {
    if (canRead) void loadRunsAndToppers();
    else setLoading(false);
  }, [canRead, loadRunsAndToppers]);

  const needsScopeId = [
    "DEPARTMENT",
    "PROGRAM_CLASS",
    "SECTION",
    "SUBJECT",
    "BATCH",
  ].includes(scopeType);

  const scopeOptions = useMemo(() => {
    switch (scopeType) {
      case "DEPARTMENT":
        return departments.map((d) => ({ id: d.id, label: `${d.code} — ${d.name}` }));
      case "PROGRAM_CLASS":
        return programs.map((p) => ({ id: p.id, label: `${p.code} — ${p.name}` }));
      case "SECTION":
        return sections.map((s) => ({
          id: s.id,
          label: `${s.batch_name ? `${s.batch_name} — ` : ""}Section ${s.name}`,
        }));
      case "SUBJECT":
        return courses.map((c) => ({ id: c.id, label: `${c.code} — ${c.title}` }));
      case "BATCH":
        return batches.map((b) => ({
          id: b.id,
          label: `${b.name}${b.program_name ? ` (${b.program_name})` : ""}`,
        }));
      case "EXAM":
        return exams.map((e) => ({ id: e.id, label: `${e.exam_code} — ${e.name}` }));
      default:
        return [];
    }
  }, [scopeType, departments, programs, sections, courses, batches, exams]);

  const handleCompute = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!academicYearId) {
      toast({ title: "Select an Academic Year", variant: "warning" });
      return;
    }
    if (needsScopeId && !scopeId) {
      toast({
        title: "Scope target required",
        description: `Select a target for ${scopeType.replace(/_/g, " ")}.`,
        variant: "warning",
      });
      return;
    }
    const effectivePreview = !canComputeOfficial ? true : isPreview;

    setComputing(true);
    try {
      const res = await computeRanking({
        exam_id: examId || null,
        academic_year_id: academicYearId,
        semester_id: semesterId || null,
        scope_type: scopeType,
        scope_id: scopeId || null,
        criteria,
        tie_break_policy: tiePolicy,
        preview: effectivePreview,
        limit: Number(limit) || 100,
      });
      setActiveRun(res.data);
      toast({
        title: effectivePreview
          ? "Preview merit list computed"
          : "Official merit list published",
        description: `Ranked ${res.data.entries?.length ?? 0} eligible student(s).`,
        variant: "success",
      });
      await loadRunsAndToppers({ preserveActiveRun: true });
    } catch (err) {
      toast({
        title: "Ranking computation failed",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setComputing(false);
    }
  };

  const handleInspectRun = async (runId: string) => {
    try {
      const res = await getRankingRun(runId);
      setActiveRun(res.data);
    } catch (err) {
      toast({
        title: "Unable to load ranking run",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    }
  };

  const entries: RankingEntryItem[] = activeRun?.entries || [];
  const top3 = entries.slice(0, 3);

  if (!canRead) {
    return (
      <Alert variant="destructive" title="Access Denied">
        You do not have permission to view academic rankings.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Rankings & Merit Lists
          </h1>
          <p className="text-sm text-muted-foreground">
            Generate official or authorized preview merit lists across semester, department, program, section, subject, batch, or historical scopes.
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void loadRunsAndToppers()}
        >
          <RefreshCw className="h-4 w-4" />
          Refresh
        </Button>
      </div>

      {/* Compute / Preview Form (only when rankings.compute or rankings.preview) */}
      {(canComputeOfficial || canPreview) && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Award className="h-5 w-5 text-primary" />
              Compute Ranking / Merit List
            </CardTitle>
            <CardDescription>
              Official rankings only consider published PASS results; authorized previews can inspect calculated results before publication.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCompute} className="space-y-4">
              <div className="grid gap-4 md:grid-cols-3 lg:grid-cols-4">
                <div className="space-y-1.5">
                  <Label>Academic Year *</Label>
                  <Select
                    value={academicYearId}
                    onChange={(e) => {
                      setAcademicYearId(e.target.value);
                      setSemesterId("");
                    }}
                    required
                  >
                    <option value="">Select Academic Year</option>
                    {academicYears.map((ay) => (
                      <option key={ay.id} value={ay.id}>
                        {ay.name}
                      </option>
                    ))}
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label>Semester (Optional)</Label>
                  <Select
                    value={semesterId}
                    onChange={(e) => setSemesterId(e.target.value)}
                  >
                    <option value="">All Semesters</option>
                    {(academicYearId
                      ? semesters.filter((s) => s.academic_year_id === academicYearId)
                      : semesters
                    ).map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label>Examination (Optional)</Label>
                  <Select
                    value={examId}
                    onChange={(e) => setExamId(e.target.value)}
                  >
                    <option value="">All Exams in Scope</option>
                    {exams.map((ex) => (
                      <option key={ex.id} value={ex.id}>
                        {ex.exam_code} — {ex.name}
                      </option>
                    ))}
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label>Scope Type</Label>
                  <Select
                    value={scopeType}
                    onChange={(e) => {
                      const nextScope = e.target.value as RankingScopeType;
                      setScopeType(nextScope);
                      setScopeId("");
                      if (nextScope === "SUBJECT") setCriteria("SUBJECT_MARKS");
                    }}
                  >
                    {SCOPE_TYPES.map((st) => (
                      <option key={st} value={st}>
                        {st.replace(/_/g, " ")}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>

              <div className="grid gap-4 md:grid-cols-3 lg:grid-cols-4">
                {scopeOptions.length > 0 && (
                  <div className="space-y-1.5">
                    <Label>
                      Scope Target {needsScopeId ? "*" : "(Optional)"}
                    </Label>
                    <Select
                      value={scopeId}
                      onChange={(e) => setScopeId(e.target.value)}
                      required={needsScopeId}
                    >
                      <option value="">Select Target</option>
                      {scopeOptions.map((opt) => (
                        <option key={opt.id} value={opt.id}>
                          {opt.label}
                        </option>
                      ))}
                    </Select>
                  </div>
                )}

                <div className="space-y-1.5">
                  <Label>Ranking Criteria</Label>
                  <Select
                    value={criteria}
                    onChange={(e) => setCriteria(e.target.value as RankingCriteria)}
                  >
                    {CRITERIA_TYPES.map((c) => (
                      <option key={c} value={c}>
                        {c.replace(/_/g, " ")}
                      </option>
                    ))}
                  </Select>
                </div>

                <div className="space-y-1.5">
                  <Label>Tie-Breaking Policy</Label>
                  <Select
                    value={tiePolicy}
                    onChange={(e) => setTiePolicy(e.target.value as TieBreakPolicy)}
                  >
                    {TIE_POLICIES.map((tp) => (
                      <option key={tp} value={tp}>
                        {tp === "COMPETITION"
                          ? "COMPETITION (1, 1, 3)"
                          : tp === "DENSE"
                          ? "DENSE (1, 1, 2)"
                          : "SECONDARY PERCENTAGE"}
                      </option>
                    ))}
                  </Select>
                </div>

                <div className="space-y-1.5">
                  <Label>Top Limit</Label>
                  <Input
                    type="number"
                    min={1}
                    max={5000}
                    value={limit}
                    onChange={(e) => setLimit(e.target.value)}
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-4 border-t border-border pt-4">
                <div className="flex items-center gap-3">
                  <Switch
                    checked={isPreview}
                    disabled={!canPreview || !canComputeOfficial}
                    onCheckedChange={setIsPreview}
                    aria-label="Toggle authorized preview mode"
                  />
                  <div>
                    <p className="text-sm font-medium text-foreground">
                      {isPreview
                        ? "Authorized Preview Mode (Non-official)"
                        : "Official Published Merit List"}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {canComputeOfficial && canPreview
                        ? "Toggle between official published rankings and pre-publication preview."
                        : canPreview
                        ? "Your role has preview-only access."
                        : "Official computation mode."}
                    </p>
                  </div>
                </div>

                <Button type="submit" loading={computing}>
                  <Play className="h-4 w-4" />
                  {isPreview ? "Run Preview Ranking" : "Compute Official Ranking"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {error && <Alert variant="destructive">{error}</Alert>}

      {/* Top 3 Topper Spotlight */}
      {loading ? (
        <div className="grid gap-4 md:grid-cols-3">
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-32 w-full" />
        </div>
      ) : top3.length > 0 ? (
        <div className="grid gap-4 md:grid-cols-3">
          {top3.map((entry, idx) => {
            const Icon = idx === 0 ? Crown : idx === 1 ? Trophy : Medal;
            const accent =
              idx === 0
                ? "border-amber-500/40 bg-amber-500/5"
                : idx === 1
                ? "border-slate-400/40 bg-slate-400/5"
                : "border-orange-500/40 bg-orange-500/5";
            return (
              <Card key={entry.id} className={accent}>
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between">
                    <Badge variant={idx === 0 ? "warning" : "outline"}>
                      Rank #{entry.rank_position}
                      {entry.tie_count > 1 ? ` (Tie ×${entry.tie_count})` : ""}
                    </Badge>
                    <Icon className="h-5 w-5 text-amber-500" />
                  </div>
                  <CardTitle className="mt-2 text-lg">
                    {entry.student_name}
                  </CardTitle>
                  <CardDescription className="font-mono text-xs">
                    {entry.roll_number} · {entry.department_code} ·{" "}
                    {entry.program_code}
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex items-baseline justify-between">
                  <span className="text-xs text-muted-foreground">
                    {activeRun?.criteria}
                  </span>
                  <span className="text-2xl font-bold text-foreground">
                    {formatDecimal(entry.score_value)}
                  </span>
                </CardContent>
              </Card>
            );
          })}
        </div>
      ) : null}

      {/* Full Merit List Table */}
      <Card>
        <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle className="text-base">
              Merit List{" "}
              {activeRun
                ? `— ${activeRun.scope_type.replace(/_/g, " ")} (${activeRun.criteria})`
                : ""}
            </CardTitle>
            <CardDescription>
              {activeRun
                ? `${activeRun.academic_year_name || ""} ${
                    activeRun.semester_name ? `· ${activeRun.semester_name}` : ""
                  } · Tie Policy: ${activeRun.tie_break_policy} · Computed ${formatDateTime(
                    activeRun.computed_at
                  )}`
                : "Compute a ranking or select a saved run below."}
            </CardDescription>
          </div>
          {activeRun && (
            <div className="flex items-center gap-2">
              <Badge variant={activeRun.is_official ? "success" : "warning"}>
                {activeRun.is_official ? "Official" : "Preview"}
              </Badge>
              <Badge variant="outline">{entries.length} Entries</Badge>
            </div>
          )}
        </CardHeader>
        <CardContent>
          {entries.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
              No ranking entries to display. Published PASS results are required for official rankings.
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Rank</TableHead>
                  <TableHead>Student</TableHead>
                  <TableHead>Dept / Program</TableHead>
                  <TableHead>Batch / Section</TableHead>
                  <TableHead>Score ({activeRun?.criteria})</TableHead>
                  <TableHead>Tie Group</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {entries.map((e) => (
                  <TableRow key={e.id}>
                    <TableCell className="font-bold">#{e.rank_position}</TableCell>
                    <TableCell>
                      <div className="font-medium">{e.student_name}</div>
                      <div className="font-mono text-xs text-muted-foreground">
                        {e.roll_number} ({e.student_uid})
                      </div>
                    </TableCell>
                    <TableCell className="text-xs">
                      {e.department_code} · {e.program_code}
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">
                      {e.batch_name}
                      {e.section_name ? ` / Sec ${e.section_name}` : ""}
                    </TableCell>
                    <TableCell className="font-mono font-semibold">
                      {formatDecimal(e.score_value)}
                    </TableCell>
                    <TableCell>
                      {e.tie_count > 1 ? (
                        <Badge variant="warning">Tied ({e.tie_count})</Badge>
                      ) : (
                        <span className="text-xs text-muted-foreground">Unique</span>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {/* Saved Ranking Runs History */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Saved Ranking Runs</CardTitle>
          <CardDescription>
            Audit history of official and preview merit list runs.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {runs.length === 0 ? (
            <p className="text-xs text-muted-foreground">No saved ranking runs yet.</p>
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Computed At</TableHead>
                    <TableHead>Scope</TableHead>
                    <TableHead>Session / Exam</TableHead>
                    <TableHead>Criteria / Tie</TableHead>
                    <TableHead>Mode</TableHead>
                    <TableHead className="text-right">Action</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {runs.map((run) => (
                    <TableRow key={run.id}>
                      <TableCell className="text-xs text-muted-foreground">
                        {formatDateTime(run.computed_at)}
                      </TableCell>
                      <TableCell className="text-xs font-medium">
                        {run.scope_type.replace(/_/g, " ")}
                      </TableCell>
                      <TableCell className="text-xs">
                        {run.academic_year_name || "—"}
                        {run.exam_code ? ` · ${run.exam_code}` : ""}
                      </TableCell>
                      <TableCell className="text-xs">
                        {run.criteria} ({run.tie_break_policy})
                      </TableCell>
                      <TableCell>
                        <Badge
                          variant={getStatusBadgeTone(
                            run.is_official ? "PUBLISHED" : "DRAFT"
                          )}
                        >
                          {run.is_official ? "Official" : "Preview"}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => void handleInspectRun(run.id)}
                        >
                          <Eye className="h-3.5 w-3.5" />
                          View List
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>

              {runsMeta && runsMeta.total_pages > 1 && (
                <div className="mt-4 flex items-center justify-between border-t border-border pt-3 text-xs text-muted-foreground">
                  <span>
                    Page {runsMeta.page} of {runsMeta.total_pages}
                  </span>
                  <div className="flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={runsMeta.page <= 1}
                      onClick={() => setRunsPage((p) => Math.max(1, p - 1))}
                    >
                      Previous
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={runsMeta.page >= runsMeta.total_pages}
                      onClick={() => setRunsPage((p) => p + 1)}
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
    </div>
  );
}

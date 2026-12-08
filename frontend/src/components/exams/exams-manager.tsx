"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  CalendarClock,
  ClipboardCheck,
  Edit2,
  Eye,
  Plus,
  RefreshCw,
  Search,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { formatDate, formatDateTime, formatDecimal, getStatusBadgeTone } from "@/lib/formatters";
import type {
  AcademicYear,
  CourseOffering,
  Department,
  PageMeta,
  Program,
  Semester,
} from "@/lib/types";
import { createExam, listExams, updateExam, type ExamPayload } from "@/lib/m7/api";
import type { ExamItem, ExamStatus, ExamType } from "@/lib/m7/types";
import { useDebounce } from "@/hooks/use-debounce";
import { useToast } from "@/hooks/use-toast";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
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

const EXAM_TYPES: ExamType[] = [
  "REGULAR",
  "MID_SEM",
  "END_SEM",
  "SUPPLEMENTARY",
  "SPECIAL",
];

const EXAM_STATUSES: ExamStatus[] = [
  "DRAFT",
  "SCHEDULED",
  "ONGOING",
  "MARKS_ENTRY",
  "VERIFICATION",
  "COMPLETED",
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

export function ExamsManager() {
  const { hasPermission } = useAuth();
  const { toast } = useToast();
  const canManage = hasPermission("exams.manage");

  const [exams, setExams] = useState<ExamItem[]>([]);
  const [meta, setMeta] = useState<PageMeta | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebounce(search, 250);
  const [typeFilter, setTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [ayFilter, setAyFilter] = useState("");
  const [semFilter, setSemFilter] = useState("");
  const [deptFilter, setDeptFilter] = useState("");
  const [progFilter, setProgFilter] = useState("");
  const [page, setPage] = useState(1);

  // Academic references
  const [academicYears, setAcademicYears] = useState<AcademicYear[]>([]);
  const [semesters, setSemesters] = useState<Semester[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [programs, setPrograms] = useState<Program[]>([]);
  const [offerings, setOfferings] = useState<CourseOffering[]>([]);

  // Modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [editingExam, setEditingExam] = useState<ExamItem | null>(null);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [examCode, setExamCode] = useState("");
  const [examType, setExamType] = useState<ExamType>("REGULAR");
  const [academicYearId, setAcademicYearId] = useState("");
  const [semesterId, setSemesterId] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [programId, setProgramId] = useState("");
  const [courseOfferingId, setCourseOfferingId] = useState("");
  const [deadline, setDeadline] = useState("");
  const [eligibilityPct, setEligibilityPct] = useState("75");
  const [status, setStatus] = useState<ExamStatus>("DRAFT");

  const loadRefs = useCallback(async () => {
    const [ayRes, semRes, deptRes, progRes, offRes] = await Promise.allSettled([
      apiFetch<AcademicYear[]>("/academic/academic-years", { params: { page_size: 100 } }),
      apiFetch<Semester[]>("/academic/semesters", { params: { page_size: 200 } }),
      apiFetch<Department[]>("/academic/departments", { params: { page_size: 200 } }),
      apiFetch<Program[]>("/academic/programs", { params: { page_size: 200 } }),
      apiFetch<CourseOffering[]>("/academic/course-offerings", { params: { page_size: 200 } }),
    ]);
    if (ayRes.status === "fulfilled") setAcademicYears(ayRes.value.data || []);
    if (semRes.status === "fulfilled") setSemesters(semRes.value.data || []);
    if (deptRes.status === "fulfilled") setDepartments(deptRes.value.data || []);
    if (progRes.status === "fulfilled") setPrograms(progRes.value.data || []);
    if (offRes.status === "fulfilled") setOfferings(offRes.value.data || []);
  }, []);

  useEffect(() => {
    void loadRefs();
  }, [loadRefs]);

  const loadExams = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listExams({
        page,
        page_size: 15,
        search: debouncedSearch || undefined,
        exam_type: typeFilter || undefined,
        status: statusFilter || undefined,
        academic_year_id: ayFilter || undefined,
        semester_id: semFilter || undefined,
        department_id: deptFilter || undefined,
        program_id: progFilter || undefined,
      });
      setExams(res.data || []);
      setMeta(res.meta || null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load examinations.");
      setExams([]);
    } finally {
      setLoading(false);
    }
  }, [page, debouncedSearch, typeFilter, statusFilter, ayFilter, semFilter, deptFilter, progFilter]);

  useEffect(() => {
    void loadExams();
  }, [loadExams]);

  const openCreateModal = () => {
    setEditingExam(null);
    setFormError(null);
    const defaultAy = academicYears.find((a) => a.is_current)?.id || academicYears[0]?.id || "";
    const matchingSem =
      semesters.find((s) => s.academic_year_id === defaultAy)?.id || semesters[0]?.id || "";
    setName("");
    setExamCode("");
    setExamType("REGULAR");
    setAcademicYearId(defaultAy);
    setSemesterId(matchingSem);
    setDepartmentId("");
    setProgramId("");
    setCourseOfferingId("");
    setDeadline("");
    setEligibilityPct("75");
    setStatus("DRAFT");
    setModalOpen(true);
  };

  const openEditModal = (exam: ExamItem) => {
    setEditingExam(exam);
    setFormError(null);
    setName(exam.name);
    setExamCode(exam.exam_code);
    setExamType(exam.exam_type);
    setAcademicYearId(exam.academic_year_id);
    setSemesterId(exam.semester_id);
    setDepartmentId(exam.department_id || "");
    setProgramId(exam.program_id || "");
    setCourseOfferingId(exam.course_offering_id || "");
    setDeadline(toDatetimeLocalValue(exam.marks_entry_deadline));
    setEligibilityPct(String(exam.eligibility_min_attendance_pct ?? "0"));
    setStatus(exam.status);
    setModalOpen(true);
  };

  const handleSaveExam = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (!name.trim() || !examCode.trim() || !academicYearId || !semesterId) {
      setFormError("Name, Exam Code, Academic Year, and Semester are required.");
      return;
    }
    const pct = Number(eligibilityPct || 0);
    if (Number.isNaN(pct) || pct < 0 || pct > 100) {
      setFormError("Eligibility attendance threshold must be between 0 and 100.");
      return;
    }

    const payload: ExamPayload = {
      name: name.trim(),
      exam_code: examCode.trim().toUpperCase(),
      exam_type: examType,
      academic_year_id: academicYearId,
      semester_id: semesterId,
      department_id: departmentId || null,
      program_id: programId || null,
      course_offering_id: courseOfferingId || null,
      marks_entry_deadline: deadline ? new Date(deadline).toISOString() : null,
      eligibility_min_attendance_pct: pct,
      status,
    };

    setSaving(true);
    try {
      if (editingExam) {
        await updateExam(editingExam.id, payload);
        toast({ title: "Examination updated", variant: "success" });
      } else {
        await createExam(payload);
        toast({ title: "Examination created", variant: "success" });
      }
      setModalOpen(false);
      await loadExams();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Failed to save examination.");
    } finally {
      setSaving(false);
    }
  };

  const modalSemesters = academicYearId
    ? semesters.filter((s) => s.academic_year_id === academicYearId)
    : semesters;

  const modalPrograms = departmentId
    ? programs.filter((p) => p.department_id === departmentId)
    : programs;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Examinations
          </h1>
          <p className="text-sm text-muted-foreground">
            Configure exam schedules, component weights, eligibility thresholds, and student registrations.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => void loadExams()}>
            <RefreshCw className="h-4 w-4" />
            Refresh
          </Button>
          {canManage && (
            <Button size="sm" onClick={openCreateModal}>
              <Plus className="h-4 w-4" />
              Create Examination
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardHeader className="pb-4">
          <div className="grid gap-3 md:grid-cols-3 lg:grid-cols-6">
            <div className="relative md:col-span-2">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search exam name or code..."
                className="pl-9"
              />
            </div>
            <Select
              aria-label="Filter by exam type"
              value={typeFilter}
              onChange={(e) => {
                setTypeFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Exam Types</option>
              {EXAM_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t.replace(/_/g, " ")}
                </option>
              ))}
            </Select>
            <Select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Statuses</option>
              {EXAM_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {s.replace(/_/g, " ")}
                </option>
              ))}
            </Select>
            <Select
              aria-label="Filter by academic year"
              value={ayFilter}
              onChange={(e) => {
                setAyFilter(e.target.value);
                setSemFilter("");
                setPage(1);
              }}
            >
              <option value="">All Academic Years</option>
              {academicYears.map((ay) => (
                <option key={ay.id} value={ay.id}>
                  {ay.name}
                </option>
              ))}
            </Select>
            <Select
              aria-label="Filter by department"
              value={deptFilter}
              onChange={(e) => {
                setDeptFilter(e.target.value);
                setProgFilter("");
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
          {(semesters.length > 0 || programs.length > 0) && (
            <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <Select
                aria-label="Filter by semester"
                value={semFilter}
                onChange={(e) => {
                  setSemFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All Semesters</option>
                {(ayFilter
                  ? semesters.filter((s) => s.academic_year_id === ayFilter)
                  : semesters
                ).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </Select>
              <Select
                aria-label="Filter by program"
                value={progFilter}
                onChange={(e) => {
                  setProgFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All Programs</option>
                {(deptFilter
                  ? programs.filter((p) => p.department_id === deptFilter)
                  : programs
                ).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.code} — {p.name}
                  </option>
                ))}
              </Select>
            </div>
          )}
        </CardHeader>

        <CardContent>
          {error && (
            <Alert variant="destructive" title="Unable to load examinations" className="mb-4">
              {error}
            </Alert>
          )}

          {loading ? (
            <div className="space-y-3">
              {Array.from({ length: 5 }).map((_, i) => (
                <Skeleton key={i} className="h-12 w-full" />
              ))}
            </div>
          ) : exams.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border py-12 text-center">
              <ClipboardCheck className="h-10 w-10 text-muted-foreground" />
              <h3 className="mt-3 text-sm font-semibold text-foreground">
                No examinations found
              </h3>
              <p className="mt-1 max-w-sm text-xs text-muted-foreground">
                Adjust your filters or create a new examination to configure components and registrations.
              </p>
              {canManage && (
                <Button size="sm" className="mt-4" onClick={openCreateModal}>
                  <Plus className="h-4 w-4" />
                  Create Examination
                </Button>
              )}
            </div>
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Exam</TableHead>
                    <TableHead>Type</TableHead>
                    <TableHead>Session / Semester</TableHead>
                    <TableHead>Scope</TableHead>
                    <TableHead>Deadline</TableHead>
                    <TableHead>Min Att %</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {exams.map((exam) => (
                    <TableRow key={exam.id}>
                      <TableCell>
                        <div className="font-medium text-foreground">
                          <Link
                            href={`/exams/${exam.id}`}
                            className="hover:text-primary hover:underline"
                          >
                            {exam.name}
                          </Link>
                        </div>
                        <div className="text-xs font-mono text-muted-foreground">
                          {exam.exam_code}
                        </div>
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline">{exam.exam_type}</Badge>
                      </TableCell>
                      <TableCell>
                        <div className="text-sm text-foreground">
                          {exam.academic_year_name || "—"}
                        </div>
                        <div className="text-xs text-muted-foreground">
                          {exam.semester_name || "—"}
                        </div>
                      </TableCell>
                      <TableCell>
                        <div className="text-xs text-foreground">
                          {exam.department_code || exam.department_name || "Institution-wide"}
                        </div>
                        {exam.program_code && (
                          <div className="text-xs text-muted-foreground">
                            {exam.program_code}
                          </div>
                        )}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {exam.marks_entry_deadline ? (
                          <span className="inline-flex items-center gap-1">
                            <CalendarClock className="h-3.5 w-3.5" />
                            {formatDate(exam.marks_entry_deadline)}
                          </span>
                        ) : (
                          "—"
                        )}
                      </TableCell>
                      <TableCell className="text-sm">
                        {formatDecimal(exam.eligibility_min_attendance_pct, 1)}%
                      </TableCell>
                      <TableCell>
                        <Badge variant={getStatusBadgeTone(exam.status)}>
                          {exam.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right">
                        <div className="inline-flex items-center justify-end gap-1.5">
                          <Link
                            href={`/exams/${exam.id}`}
                            className="inline-flex h-8 items-center gap-1 rounded-md border border-input bg-background px-2.5 text-xs font-medium text-foreground hover:bg-accent"
                          >
                            <Eye className="h-3.5 w-3.5" />
                            Configure
                          </Link>
                          {canManage && (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => openEditModal(exam)}
                              aria-label={`Edit ${exam.name}`}
                            >
                              <Edit2 className="h-3.5 w-3.5" />
                            </Button>
                          )}
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>

              {meta && meta.total_pages > 1 && (
                <div className="mt-4 flex items-center justify-between border-t border-border pt-4 text-xs text-muted-foreground">
                  <span>
                    Page {meta.page} of {meta.total_pages} ({meta.total} exams)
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

      <Dialog open={modalOpen} onOpenChange={setModalOpen}>
        <DialogContent
          className="max-w-2xl"
          onClose={() => setModalOpen(false)}
        >
          <DialogHeader>
            <DialogTitle>
              {editingExam ? "Edit Examination" : "Create Examination"}
            </DialogTitle>
            <DialogDescription>
              Define the examination session, scope, marks entry deadline, and attendance threshold.
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleSaveExam} className="mt-4 space-y-4">
            {formError && <Alert variant="destructive">{formError}</Alert>}

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="exam-name">Examination Name *</Label>
                <Input
                  id="exam-name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="End Semester Examination Dec 2026"
                  required
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="exam-code">Exam Code *</Label>
                <Input
                  id="exam-code"
                  value={examCode}
                  onChange={(e) => setExamCode(e.target.value)}
                  placeholder="ENDSEM-2026-ODD"
                  required
                />
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-3">
              <div className="space-y-1.5">
                <Label htmlFor="exam-type">Exam Type *</Label>
                <Select
                  id="exam-type"
                  value={examType}
                  onChange={(e) => setExamType(e.target.value as ExamType)}
                >
                  {EXAM_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="exam-ay">Academic Year *</Label>
                <Select
                  id="exam-ay"
                  value={academicYearId}
                  onChange={(e) => {
                    const nextAy = e.target.value;
                    setAcademicYearId(nextAy);
                    const matchSem = semesters.find((s) => s.academic_year_id === nextAy);
                    if (matchSem) setSemesterId(matchSem.id);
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
                <Label htmlFor="exam-sem">Semester *</Label>
                <Select
                  id="exam-sem"
                  value={semesterId}
                  onChange={(e) => setSemesterId(e.target.value)}
                  required
                >
                  <option value="">Select Semester</option>
                  {modalSemesters.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </Select>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-3">
              <div className="space-y-1.5">
                <Label htmlFor="exam-dept">Department (Optional)</Label>
                <Select
                  id="exam-dept"
                  value={departmentId}
                  onChange={(e) => {
                    setDepartmentId(e.target.value);
                    setProgramId("");
                  }}
                >
                  <option value="">Institution-wide</option>
                  {departments.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.code} — {d.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="exam-prog">Program (Optional)</Label>
                <Select
                  id="exam-prog"
                  value={programId}
                  onChange={(e) => setProgramId(e.target.value)}
                >
                  <option value="">All Programs</option>
                  {modalPrograms.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.code} — {p.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="exam-off">Course Offering (Optional)</Label>
                <Select
                  id="exam-off"
                  value={courseOfferingId}
                  onChange={(e) => setCourseOfferingId(e.target.value)}
                >
                  <option value="">Multi-subject Exam</option>
                  {offerings.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.course_code} — {o.course_title} ({o.batch_name})
                    </option>
                  ))}
                </Select>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-3">
              <div className="space-y-1.5">
                <Label htmlFor="exam-deadline">Marks Entry Deadline</Label>
                <Input
                  id="exam-deadline"
                  type="datetime-local"
                  value={deadline}
                  onChange={(e) => setDeadline(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="exam-att">Min Attendance %</Label>
                <Input
                  id="exam-att"
                  type="number"
                  min={0}
                  max={100}
                  step="0.5"
                  value={eligibilityPct}
                  onChange={(e) => setEligibilityPct(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="exam-status">Status</Label>
                <Select
                  id="exam-status"
                  value={status}
                  onChange={(e) => setStatus(e.target.value as ExamStatus)}
                >
                  {EXAM_STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </Select>
              </div>
            </div>

            {editingExam && (
              <p className="text-xs text-muted-foreground">
                Last updated: {formatDateTime(editingExam.updated_at)}
              </p>
            )}

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setModalOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={saving}>
                {editingExam ? "Save Changes" : "Create Examination"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

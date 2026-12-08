"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Edit2, Plus, RefreshCw, Search } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { formatDate, formatDecimal, getStatusBadgeTone } from "@/lib/formatters";
import type {
  AcademicYear,
  Batch,
  Course,
  Department,
  FacultyMember,
  PageMeta,
  Program,
  Section,
  Semester,
} from "@/lib/types";
import { useDebounce } from "@/hooks/use-debounce";
import { useToast } from "@/hooks/use-toast";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import { Switch } from "@/components/ui/switch";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

type AcademicTabKey =
  | "institutions"
  | "departments"
  | "programs"
  | "academic-years"
  | "semesters"
  | "batches"
  | "sections"
  | "courses"
  | "course-offerings";

const TAB_CONFIG: Array<{ key: AcademicTabKey; label: string }> = [
  { key: "institutions", label: "Institutions" },
  { key: "departments", label: "Departments" },
  { key: "programs", label: "Programs" },
  { key: "academic-years", label: "Academic Years" },
  { key: "semesters", label: "Semesters" },
  { key: "batches", label: "Batches" },
  { key: "sections", label: "Sections" },
  { key: "courses", label: "Courses" },
  { key: "course-offerings", label: "Course Offerings" },
];

export function AcademicManager() {
  const { hasPermission, hasRole } = useAuth();
  const { toast } = useToast();
  const canManage = hasPermission("academic.manage");
  const canManageOfferings =
    canManage || hasRole("Department HOD") || hasRole("College Administrator") || hasRole("Super Administrator");

  const [tab, setTab] = useState<AcademicTabKey>("departments");
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebounce(search, 250);
  const [page, setPage] = useState(1);
  const [meta, setMeta] = useState<PageMeta | null>(null);
  const [rows, setRows] = useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Reference lists for dropdowns
  const [departments, setDepartments] = useState<Department[]>([]);
  const [programs, setPrograms] = useState<Program[]>([]);
  const [academicYears, setAcademicYears] = useState<AcademicYear[]>([]);
  const [semesters, setSemesters] = useState<Semester[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [sections, setSections] = useState<Section[]>([]);
  const [courses, setCourses] = useState<Course[]>([]);
  const [facultyList, setFacultyList] = useState<FacultyMember[]>([]);

  // Modal state
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [formState, setFormState] = useState<Record<string, unknown>>({});
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const loadReferences = useCallback(async () => {
    try {
      const [dRes, pRes, ayRes, sRes, bRes, secRes, cRes, fRes] =
        await Promise.allSettled([
          apiFetch<Department[]>("/academic/departments", { params: { page_size: 200 } }),
          apiFetch<Program[]>("/academic/programs", { params: { page_size: 200 } }),
          apiFetch<AcademicYear[]>("/academic/academic-years", { params: { page_size: 100 } }),
          apiFetch<Semester[]>("/academic/semesters", { params: { page_size: 200 } }),
          apiFetch<Batch[]>("/academic/batches", { params: { page_size: 200 } }),
          apiFetch<Section[]>("/academic/sections", { params: { page_size: 200 } }),
          apiFetch<Course[]>("/academic/courses", { params: { page_size: 200 } }),
          apiFetch<FacultyMember[]>("/faculty", { params: { page_size: 200 } }),
        ]);
      if (dRes.status === "fulfilled") setDepartments(dRes.value.data || []);
      if (pRes.status === "fulfilled") setPrograms(pRes.value.data || []);
      if (ayRes.status === "fulfilled") setAcademicYears(ayRes.value.data || []);
      if (sRes.status === "fulfilled") setSemesters(sRes.value.data || []);
      if (bRes.status === "fulfilled") setBatches(bRes.value.data || []);
      if (secRes.status === "fulfilled") setSections(secRes.value.data || []);
      if (cRes.status === "fulfilled") setCourses(cRes.value.data || []);
      if (fRes.status === "fulfilled") setFacultyList(fRes.value.data || []);
    } catch {
      // silent
    }
  }, []);

  useEffect(() => {
    void loadReferences();
  }, [loadReferences]);

  const loadTab = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const supportsSearch = [
        "institutions",
        "departments",
        "programs",
        "courses",
      ].includes(tab);
      const res = await apiFetch<Array<Record<string, unknown>>>(
        `/academic/${tab}`,
        {
          params: {
            page,
            page_size: 20,
            search: supportsSearch && debouncedSearch ? debouncedSearch : undefined,
          },
        }
      );
      setRows(res.data || []);
      setMeta(res.meta || null);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : `Failed to load ${tab}.`
      );
      setRows([]);
    } finally {
      setLoading(false);
    }
  }, [tab, page, debouncedSearch]);

  useEffect(() => {
    void loadTab();
  }, [loadTab]);

  const openCreateModal = () => {
    setEditingId(null);
    setFormError(null);
    if (tab === "institutions") {
      setFormState({ code: "", name: "", short_name: "", contact_email: "", is_active: true });
    } else if (tab === "departments") {
      setFormState({ code: "", name: "", is_active: true });
    } else if (tab === "programs") {
      setFormState({
        department_id: departments[0]?.id || "",
        code: "",
        name: "",
        degree_type: "UG",
        duration_semesters: 8,
        total_credits: 160,
        is_active: true,
      });
    } else if (tab === "academic-years") {
      setFormState({
        name: "",
        code: "",
        start_date: "",
        end_date: "",
        is_current: false,
        is_active: true,
      });
    } else if (tab === "semesters") {
      setFormState({
        academic_year_id: academicYears[0]?.id || "",
        program_id: "",
        semester_number: 1,
        name: "",
        start_date: "",
        end_date: "",
        status: "PLANNED",
      });
    } else if (tab === "batches") {
      setFormState({
        program_id: programs[0]?.id || "",
        name: "",
        admission_year: new Date().getFullYear(),
        is_active: true,
      });
    } else if (tab === "sections") {
      setFormState({
        batch_id: batches[0]?.id || "",
        name: "",
        capacity: 60,
        is_active: true,
      });
    } else if (tab === "courses") {
      setFormState({
        department_id: departments[0]?.id || "",
        code: "",
        title: "",
        credits: 4,
        course_type: "CORE",
        max_marks: 100,
        passing_percentage: 40,
        is_active: true,
      });
    } else if (tab === "course-offerings") {
      setFormState({
        course_id: courses[0]?.id || "",
        department_id: departments[0]?.id || "",
        program_id: programs[0]?.id || "",
        academic_year_id: academicYears[0]?.id || "",
        semester_id: semesters[0]?.id || "",
        batch_id: batches[0]?.id || "",
        section_id: "",
        faculty_id: "",
        is_active: true,
      });
    }
    setDialogOpen(true);
  };

  const openEditModal = (row: Record<string, unknown>) => {
    setEditingId(String(row.id));
    setFormError(null);
    setFormState({ ...row });
    setDialogOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFormError(null);

    try {
      const payload = { ...formState };
      // Clean empty string optional fields to null
      for (const opt of ["program_id", "section_id", "faculty_id", "start_date", "end_date", "short_name", "contact_email", "contact_phone", "address", "website", "grading_policy_notes"]) {
        if (payload[opt] === "") payload[opt] = null;
      }
      if (payload.duration_semesters !== undefined) {
        payload.duration_semesters = Number(payload.duration_semesters);
      }
      if (payload.semester_number !== undefined) {
        payload.semester_number = Number(payload.semester_number);
      }
      if (payload.admission_year !== undefined) {
        payload.admission_year = Number(payload.admission_year);
      }
      if (payload.capacity !== undefined && payload.capacity !== null && payload.capacity !== "") {
        payload.capacity = Number(payload.capacity);
      } else if (payload.capacity === "") {
        payload.capacity = null;
      }

      if (editingId) {
        await apiFetch(`/academic/${tab}/${editingId}`, {
          method: "PATCH",
          body: payload,
        });
        toast({ title: "Record updated", variant: "success" });
      } else {
        await apiFetch(`/academic/${tab}`, {
          method: "POST",
          body: payload,
        });
        toast({ title: "Record created", variant: "success" });
      }
      setDialogOpen(false);
      await Promise.all([loadTab(), loadReferences()]);
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message : "Failed to save record."
      );
    } finally {
      setSaving(false);
    }
  };

  const showCreateButton =
    tab === "course-offerings" ? canManageOfferings : canManage;

  const deptName = (id?: unknown) =>
    departments.find((d) => d.id === id)?.code || String(id || "—");
  const progName = (id?: unknown) =>
    programs.find((p) => p.id === id)?.code || String(id || "—");
  const ayName = (id?: unknown) =>
    academicYears.find((a) => a.id === id)?.name || String(id || "—");
  const batchName = (id?: unknown) =>
    batches.find((b) => b.id === id)?.name || String(id || "—");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Academic Structure
          </h1>
          <p className="text-sm text-muted-foreground">
            Manage configurable institutions, departments, programs, sessions,
            semesters, batches, sections, courses, and course offerings.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => void loadTab()}>
            <RefreshCw className="h-4 w-4" />
            Refresh
          </Button>
          {showCreateButton && (
            <Button size="sm" onClick={openCreateModal}>
              <Plus className="h-4 w-4" />
              Add {TAB_CONFIG.find((t) => t.key === tab)?.label.replace(/s$/, "")}
            </Button>
          )}
        </div>
      </div>

      <Tabs
        value={tab}
        onValueChange={(val) => {
          setTab(val as AcademicTabKey);
          setPage(1);
          setSearch("");
        }}
      >
        <TabsList className="w-full justify-start overflow-x-auto">
          {TAB_CONFIG.map((t) => (
            <TabsTrigger key={t.key} value={t.key}>
              {t.label}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3 pb-3">
          <CardTitle className="text-base">
            {TAB_CONFIG.find((t) => t.key === tab)?.label}
          </CardTitle>
          {["institutions", "departments", "programs", "courses"].includes(tab) && (
            <div className="relative w-full max-w-xs">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search by code or name..."
                className="h-8 pl-8 text-sm"
              />
            </div>
          )}
        </CardHeader>
        <CardContent>
          {error && (
            <Alert variant="destructive" className="mb-4">
              {error}
            </Alert>
          )}

          {loading ? (
            <div className="space-y-2">
              {Array.from({ length: 5 }).map((_, idx) => (
                <Skeleton key={idx} className="h-10 w-full" />
              ))}
            </div>
          ) : rows.length === 0 ? (
            <div className="py-10 text-center text-sm text-muted-foreground">
              No records found for this view.
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  {tab === "institutions" && (
                    <>
                      <TableHead>Code</TableHead>
                      <TableHead>Name</TableHead>
                      <TableHead>Contact Email</TableHead>
                      <TableHead>Status</TableHead>
                    </>
                  )}
                  {tab === "departments" && (
                    <>
                      <TableHead>Code</TableHead>
                      <TableHead>Department Name</TableHead>
                      <TableHead>Status</TableHead>
                    </>
                  )}
                  {tab === "programs" && (
                    <>
                      <TableHead>Code</TableHead>
                      <TableHead>Program Name</TableHead>
                      <TableHead>Dept</TableHead>
                      <TableHead>Degree</TableHead>
                      <TableHead>Semesters</TableHead>
                      <TableHead>Credits</TableHead>
                      <TableHead>Status</TableHead>
                    </>
                  )}
                  {tab === "academic-years" && (
                    <>
                      <TableHead>Code</TableHead>
                      <TableHead>Session</TableHead>
                      <TableHead>Start Date</TableHead>
                      <TableHead>End Date</TableHead>
                      <TableHead>Current</TableHead>
                      <TableHead>Status</TableHead>
                    </>
                  )}
                  {tab === "semesters" && (
                    <>
                      <TableHead>Sem #</TableHead>
                      <TableHead>Name</TableHead>
                      <TableHead>Academic Year</TableHead>
                      <TableHead>Dates</TableHead>
                      <TableHead>Status</TableHead>
                    </>
                  )}
                  {tab === "batches" && (
                    <>
                      <TableHead>Batch</TableHead>
                      <TableHead>Program</TableHead>
                      <TableHead>Admission Year</TableHead>
                      <TableHead>Status</TableHead>
                    </>
                  )}
                  {tab === "sections" && (
                    <>
                      <TableHead>Section</TableHead>
                      <TableHead>Batch</TableHead>
                      <TableHead>Capacity</TableHead>
                      <TableHead>Status</TableHead>
                    </>
                  )}
                  {tab === "courses" && (
                    <>
                      <TableHead>Code</TableHead>
                      <TableHead>Title</TableHead>
                      <TableHead>Dept</TableHead>
                      <TableHead>Type</TableHead>
                      <TableHead>Credits</TableHead>
                      <TableHead>Max / Pass%</TableHead>
                      <TableHead>Status</TableHead>
                    </>
                  )}
                  {tab === "course-offerings" && (
                    <>
                      <TableHead>Course</TableHead>
                      <TableHead>Program / Dept</TableHead>
                      <TableHead>Session / Semester</TableHead>
                      <TableHead>Batch / Section</TableHead>
                      <TableHead>Faculty</TableHead>
                      <TableHead>Status</TableHead>
                    </>
                  )}
                  {showCreateButton && <TableHead className="text-right">Actions</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((r) => {
                  const id = String(r.id);
                  return (
                    <TableRow key={id}>
                      {tab === "institutions" && (
                        <>
                          <TableCell className="font-mono text-xs font-semibold">
                            {String(r.code)}
                          </TableCell>
                          <TableCell className="font-medium">{String(r.name)}</TableCell>
                          <TableCell className="text-muted-foreground">
                            {String(r.contact_email || "—")}
                          </TableCell>
                          <TableCell>
                            <Badge variant={r.is_active ? "success" : "secondary"}>
                              {r.is_active ? "ACTIVE" : "INACTIVE"}
                            </Badge>
                          </TableCell>
                        </>
                      )}
                      {tab === "departments" && (
                        <>
                          <TableCell className="font-mono text-xs font-semibold">
                            {String(r.code)}
                          </TableCell>
                          <TableCell className="font-medium">{String(r.name)}</TableCell>
                          <TableCell>
                            <Badge variant={r.is_active ? "success" : "secondary"}>
                              {r.is_active ? "ACTIVE" : "INACTIVE"}
                            </Badge>
                          </TableCell>
                        </>
                      )}
                      {tab === "programs" && (
                        <>
                          <TableCell className="font-mono text-xs font-semibold">
                            {String(r.code)}
                          </TableCell>
                          <TableCell className="font-medium">{String(r.name)}</TableCell>
                          <TableCell>{deptName(r.department_id)}</TableCell>
                          <TableCell>
                            <Badge variant="outline">{String(r.degree_type)}</Badge>
                          </TableCell>
                          <TableCell className="tabular-nums">
                            {String(r.duration_semesters)}
                          </TableCell>
                          <TableCell className="tabular-nums">
                            {formatDecimal(r.total_credits as number)}
                          </TableCell>
                          <TableCell>
                            <Badge variant={r.is_active ? "success" : "secondary"}>
                              {r.is_active ? "ACTIVE" : "INACTIVE"}
                            </Badge>
                          </TableCell>
                        </>
                      )}
                      {tab === "academic-years" && (
                        <>
                          <TableCell className="font-mono text-xs font-semibold">
                            {String(r.code)}
                          </TableCell>
                          <TableCell className="font-medium">{String(r.name)}</TableCell>
                          <TableCell>{formatDate(r.start_date as string)}</TableCell>
                          <TableCell>{formatDate(r.end_date as string)}</TableCell>
                          <TableCell>
                            {r.is_current ? (
                              <Badge variant="default">Current</Badge>
                            ) : (
                              <span className="text-xs text-muted-foreground">No</span>
                            )}
                          </TableCell>
                          <TableCell>
                            <Badge variant={r.is_active ? "success" : "secondary"}>
                              {r.is_active ? "ACTIVE" : "INACTIVE"}
                            </Badge>
                          </TableCell>
                        </>
                      )}
                      {tab === "semesters" && (
                        <>
                          <TableCell className="tabular-nums font-semibold">
                            {String(r.semester_number)}
                          </TableCell>
                          <TableCell className="font-medium">{String(r.name)}</TableCell>
                          <TableCell>{ayName(r.academic_year_id)}</TableCell>
                          <TableCell className="text-xs text-muted-foreground">
                            {formatDate(r.start_date as string)} –{" "}
                            {formatDate(r.end_date as string)}
                          </TableCell>
                          <TableCell>
                            <Badge variant={getStatusBadgeTone(String(r.status))}>
                              {String(r.status)}
                            </Badge>
                          </TableCell>
                        </>
                      )}
                      {tab === "batches" && (
                        <>
                          <TableCell className="font-medium">{String(r.name)}</TableCell>
                          <TableCell>{progName(r.program_id)}</TableCell>
                          <TableCell className="tabular-nums">
                            {String(r.admission_year)}
                          </TableCell>
                          <TableCell>
                            <Badge variant={r.is_active ? "success" : "secondary"}>
                              {r.is_active ? "ACTIVE" : "INACTIVE"}
                            </Badge>
                          </TableCell>
                        </>
                      )}
                      {tab === "sections" && (
                        <>
                          <TableCell className="font-semibold">
                            Section {String(r.name)}
                          </TableCell>
                          <TableCell>{batchName(r.batch_id)}</TableCell>
                          <TableCell className="tabular-nums">
                            {r.capacity ? String(r.capacity) : "—"}
                          </TableCell>
                          <TableCell>
                            <Badge variant={r.is_active ? "success" : "secondary"}>
                              {r.is_active ? "ACTIVE" : "INACTIVE"}
                            </Badge>
                          </TableCell>
                        </>
                      )}
                      {tab === "courses" && (
                        <>
                          <TableCell className="font-mono text-xs font-semibold">
                            {String(r.code)}
                          </TableCell>
                          <TableCell className="font-medium">{String(r.title)}</TableCell>
                          <TableCell>{deptName(r.department_id)}</TableCell>
                          <TableCell>
                            <Badge variant="outline">{String(r.course_type)}</Badge>
                          </TableCell>
                          <TableCell className="tabular-nums">
                            {formatDecimal(r.credits as number)}
                          </TableCell>
                          <TableCell className="tabular-nums text-xs">
                            {formatDecimal(r.max_marks as number, 0)} /{" "}
                            {formatDecimal(r.passing_percentage as number, 0)}%
                          </TableCell>
                          <TableCell>
                            <Badge variant={r.is_active ? "success" : "secondary"}>
                              {r.is_active ? "ACTIVE" : "INACTIVE"}
                            </Badge>
                          </TableCell>
                        </>
                      )}
                      {tab === "course-offerings" && (
                        <>
                          <TableCell>
                            <p className="font-medium">
                              {String(r.course_code || "")} —{" "}
                              {String(r.course_title || "")}
                            </p>
                          </TableCell>
                          <TableCell className="text-xs">
                            {String(r.program_code || progName(r.program_id))} (
                            {String(r.department_code || deptName(r.department_id))})
                          </TableCell>
                          <TableCell className="text-xs">
                            {String(r.academic_year_name || "")} ·{" "}
                            {String(r.semester_name || "")}
                          </TableCell>
                          <TableCell className="text-xs">
                            {String(r.batch_name || "")}
                            {r.section_name ? ` · Sec ${String(r.section_name)}` : ""}
                          </TableCell>
                          <TableCell className="text-xs">
                            {String(r.faculty_name || "Unassigned")}
                          </TableCell>
                          <TableCell>
                            <Badge variant={r.is_active ? "success" : "secondary"}>
                              {r.is_active ? "ACTIVE" : "INACTIVE"}
                            </Badge>
                          </TableCell>
                        </>
                      )}
                      {showCreateButton && (
                        <TableCell className="text-right">
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => openEditModal(r)}
                          >
                            <Edit2 className="h-3.5 w-3.5" />
                            Edit
                          </Button>
                        </TableCell>
                      )}
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}

          {meta && meta.total_pages > 1 && (
            <div className="mt-4 flex items-center justify-between text-xs text-muted-foreground">
              <span>
                Page {meta.page} of {meta.total_pages} ({meta.total} total)
              </span>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page >= meta.total_pages}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Create / Edit Dialog */}
      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent onClose={() => setDialogOpen(false)}>
          <DialogHeader>
            <DialogTitle>
              {editingId ? "Edit" : "Create"}{" "}
              {TAB_CONFIG.find((t) => t.key === tab)?.label.replace(/s$/, "")}
            </DialogTitle>
            <DialogDescription>
              Changes are validated and persisted directly to PostgreSQL.
            </DialogDescription>
          </DialogHeader>

          {formError && (
            <Alert variant="destructive" className="mt-3">
              {formError}
            </Alert>
          )}

          <form onSubmit={handleSave} className="mt-4 space-y-3">
            {(tab === "institutions" || tab === "departments" || tab === "programs" || tab === "academic-years" || tab === "courses") && (
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1">
                  <Label>Code</Label>
                  <Input
                    required
                    value={String(formState.code ?? "")}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, code: e.target.value }))
                    }
                  />
                </div>
                <div className="space-y-1">
                  <Label>{tab === "courses" ? "Title" : "Name"}</Label>
                  <Input
                    required
                    value={String(
                      tab === "courses"
                        ? formState.title ?? ""
                        : formState.name ?? ""
                    )}
                    onChange={(e) =>
                      setFormState((s) => ({
                        ...s,
                        [tab === "courses" ? "title" : "name"]: e.target.value,
                      }))
                    }
                  />
                </div>
              </div>
            )}

            {tab === "institutions" && (
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1">
                  <Label>Short Name</Label>
                  <Input
                    value={String(formState.short_name ?? "")}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, short_name: e.target.value }))
                    }
                  />
                </div>
                <div className="space-y-1">
                  <Label>Contact Email</Label>
                  <Input
                    type="email"
                    value={String(formState.contact_email ?? "")}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, contact_email: e.target.value }))
                    }
                  />
                </div>
              </div>
            )}

            {(tab === "programs" || tab === "courses") && (
              <div className="space-y-1">
                <Label>Department</Label>
                <Select
                  value={String(formState.department_id ?? "")}
                  onChange={(e) =>
                    setFormState((s) => ({ ...s, department_id: e.target.value }))
                  }
                >
                  {departments.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.code} — {d.name}
                    </option>
                  ))}
                </Select>
              </div>
            )}

            {tab === "programs" && (
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="space-y-1">
                  <Label>Degree Type</Label>
                  <Select
                    value={String(formState.degree_type ?? "UG")}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, degree_type: e.target.value }))
                    }
                  >
                    <option value="UG">UG</option>
                    <option value="PG">PG</option>
                    <option value="DIPLOMA">DIPLOMA</option>
                    <option value="PHD">PHD</option>
                  </Select>
                </div>
                <div className="space-y-1">
                  <Label>Duration (Semesters)</Label>
                  <Input
                    type="number"
                    min={1}
                    max={20}
                    value={String(formState.duration_semesters ?? 8)}
                    onChange={(e) =>
                      setFormState((s) => ({
                        ...s,
                        duration_semesters: e.target.value,
                      }))
                    }
                  />
                </div>
                <div className="space-y-1">
                  <Label>Total Credits</Label>
                  <Input
                    type="number"
                    step="0.5"
                    value={String(formState.total_credits ?? 160)}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, total_credits: e.target.value }))
                    }
                  />
                </div>
              </div>
            )}

            {tab === "academic-years" && (
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1">
                  <Label>Start Date</Label>
                  <Input
                    type="date"
                    required
                    value={String(formState.start_date ?? "")}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, start_date: e.target.value }))
                    }
                  />
                </div>
                <div className="space-y-1">
                  <Label>End Date</Label>
                  <Input
                    type="date"
                    required
                    value={String(formState.end_date ?? "")}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, end_date: e.target.value }))
                    }
                  />
                </div>
                <div className="flex items-center gap-2 pt-1">
                  <Switch
                    checked={Boolean(formState.is_current)}
                    onCheckedChange={(val) =>
                      setFormState((s) => ({ ...s, is_current: val }))
                    }
                    aria-label="Current academic year"
                  />
                  <Label>Current Academic Year</Label>
                </div>
              </div>
            )}

            {tab === "semesters" && (
              <>
                <div className="grid gap-3 sm:grid-cols-2">
                  {!editingId && (
                    <div className="space-y-1">
                      <Label>Academic Year</Label>
                      <Select
                        value={String(formState.academic_year_id ?? "")}
                        onChange={(e) =>
                          setFormState((s) => ({
                            ...s,
                            academic_year_id: e.target.value,
                          }))
                        }
                      >
                        {academicYears.map((a) => (
                          <option key={a.id} value={a.id}>
                            {a.name}
                          </option>
                        ))}
                      </Select>
                    </div>
                  )}
                  <div className="space-y-1">
                    <Label>Semester Number</Label>
                    <Input
                      type="number"
                      min={1}
                      max={20}
                      required
                      value={String(formState.semester_number ?? 1)}
                      onChange={(e) =>
                        setFormState((s) => ({
                          ...s,
                          semester_number: e.target.value,
                        }))
                      }
                    />
                  </div>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <Label>Name</Label>
                    <Input
                      required
                      value={String(formState.name ?? "")}
                      onChange={(e) =>
                        setFormState((s) => ({ ...s, name: e.target.value }))
                      }
                    />
                  </div>
                  <div className="space-y-1">
                    <Label>Status</Label>
                    <Select
                      value={String(formState.status ?? "PLANNED")}
                      onChange={(e) =>
                        setFormState((s) => ({ ...s, status: e.target.value }))
                      }
                    >
                      <option value="PLANNED">PLANNED</option>
                      <option value="ACTIVE">ACTIVE</option>
                      <option value="CLOSED">CLOSED</option>
                    </Select>
                  </div>
                </div>
              </>
            )}

            {tab === "batches" && (
              <div className="grid gap-3 sm:grid-cols-2">
                {!editingId && (
                  <div className="space-y-1 sm:col-span-2">
                    <Label>Program</Label>
                    <Select
                      value={String(formState.program_id ?? "")}
                      onChange={(e) =>
                        setFormState((s) => ({ ...s, program_id: e.target.value }))
                      }
                    >
                      {programs.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.code} — {p.name}
                        </option>
                      ))}
                    </Select>
                  </div>
                )}
                <div className="space-y-1">
                  <Label>Batch Name</Label>
                  <Input
                    required
                    placeholder="2025-2029"
                    value={String(formState.name ?? "")}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, name: e.target.value }))
                    }
                  />
                </div>
                <div className="space-y-1">
                  <Label>Admission Year</Label>
                  <Input
                    type="number"
                    required
                    value={String(formState.admission_year ?? 2025)}
                    onChange={(e) =>
                      setFormState((s) => ({
                        ...s,
                        admission_year: e.target.value,
                      }))
                    }
                  />
                </div>
              </div>
            )}

            {tab === "sections" && (
              <div className="grid gap-3 sm:grid-cols-2">
                {!editingId && (
                  <div className="space-y-1 sm:col-span-2">
                    <Label>Batch</Label>
                    <Select
                      value={String(formState.batch_id ?? "")}
                      onChange={(e) =>
                        setFormState((s) => ({ ...s, batch_id: e.target.value }))
                      }
                    >
                      {batches.map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.name} ({progName(b.program_id)})
                        </option>
                      ))}
                    </Select>
                  </div>
                )}
                <div className="space-y-1">
                  <Label>Section Name</Label>
                  <Input
                    required
                    placeholder="A"
                    value={String(formState.name ?? "")}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, name: e.target.value }))
                    }
                  />
                </div>
                <div className="space-y-1">
                  <Label>Capacity</Label>
                  <Input
                    type="number"
                    min={1}
                    value={String(formState.capacity ?? "")}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, capacity: e.target.value }))
                    }
                  />
                </div>
              </div>
            )}

            {tab === "courses" && (
              <div className="grid gap-3 sm:grid-cols-4">
                <div className="space-y-1">
                  <Label>Type</Label>
                  <Select
                    value={String(formState.course_type ?? "CORE")}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, course_type: e.target.value }))
                    }
                  >
                    <option value="CORE">CORE</option>
                    <option value="ELECTIVE">ELECTIVE</option>
                    <option value="LAB">LAB</option>
                    <option value="PROJECT">PROJECT</option>
                  </Select>
                </div>
                <div className="space-y-1">
                  <Label>Credits</Label>
                  <Input
                    type="number"
                    step="0.5"
                    required
                    value={String(formState.credits ?? 4)}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, credits: e.target.value }))
                    }
                  />
                </div>
                <div className="space-y-1">
                  <Label>Max Marks</Label>
                  <Input
                    type="number"
                    required
                    value={String(formState.max_marks ?? 100)}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, max_marks: e.target.value }))
                    }
                  />
                </div>
                <div className="space-y-1">
                  <Label>Pass %</Label>
                  <Input
                    type="number"
                    required
                    value={String(formState.passing_percentage ?? 40)}
                    onChange={(e) =>
                      setFormState((s) => ({
                        ...s,
                        passing_percentage: e.target.value,
                      }))
                    }
                  />
                </div>
              </div>
            )}

            {tab === "course-offerings" && (
              <div className="grid gap-3 sm:grid-cols-2">
                {!editingId && (
                  <>
                    <div className="space-y-1">
                      <Label>Course</Label>
                      <Select
                        value={String(formState.course_id ?? "")}
                        onChange={(e) =>
                          setFormState((s) => ({ ...s, course_id: e.target.value }))
                        }
                      >
                        {courses.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.code} — {c.title}
                          </option>
                        ))}
                      </Select>
                    </div>
                    <div className="space-y-1">
                      <Label>Department</Label>
                      <Select
                        value={String(formState.department_id ?? "")}
                        onChange={(e) =>
                          setFormState((s) => ({
                            ...s,
                            department_id: e.target.value,
                          }))
                        }
                      >
                        {departments.map((d) => (
                          <option key={d.id} value={d.id}>
                            {d.code} — {d.name}
                          </option>
                        ))}
                      </Select>
                    </div>
                    <div className="space-y-1">
                      <Label>Program</Label>
                      <Select
                        value={String(formState.program_id ?? "")}
                        onChange={(e) =>
                          setFormState((s) => ({ ...s, program_id: e.target.value }))
                        }
                      >
                        {programs.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.code} — {p.name}
                          </option>
                        ))}
                      </Select>
                    </div>
                    <div className="space-y-1">
                      <Label>Academic Year</Label>
                      <Select
                        value={String(formState.academic_year_id ?? "")}
                        onChange={(e) =>
                          setFormState((s) => ({
                            ...s,
                            academic_year_id: e.target.value,
                          }))
                        }
                      >
                        {academicYears.map((a) => (
                          <option key={a.id} value={a.id}>
                            {a.name}
                          </option>
                        ))}
                      </Select>
                    </div>
                    <div className="space-y-1">
                      <Label>Semester</Label>
                      <Select
                        value={String(formState.semester_id ?? "")}
                        onChange={(e) =>
                          setFormState((s) => ({ ...s, semester_id: e.target.value }))
                        }
                      >
                        {semesters.map((s) => (
                          <option key={s.id} value={s.id}>
                            {s.name}
                          </option>
                        ))}
                      </Select>
                    </div>
                    <div className="space-y-1">
                      <Label>Batch</Label>
                      <Select
                        value={String(formState.batch_id ?? "")}
                        onChange={(e) =>
                          setFormState((s) => ({ ...s, batch_id: e.target.value }))
                        }
                      >
                        {batches.map((b) => (
                          <option key={b.id} value={b.id}>
                            {b.name} ({progName(b.program_id)})
                          </option>
                        ))}
                      </Select>
                    </div>
                  </>
                )}
                <div className="space-y-1">
                  <Label>Section (optional)</Label>
                  <Select
                    value={String(formState.section_id ?? "")}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, section_id: e.target.value }))
                    }
                  >
                    <option value="">All sections</option>
                    {sections.map((sec) => (
                      <option key={sec.id} value={sec.id}>
                        {sec.name} ({batchName(sec.batch_id)})
                      </option>
                    ))}
                  </Select>
                </div>
                <div className="space-y-1">
                  <Label>Assigned Faculty</Label>
                  <Select
                    value={String(formState.faculty_id ?? "")}
                    onChange={(e) =>
                      setFormState((s) => ({ ...s, faculty_id: e.target.value }))
                    }
                  >
                    <option value="">Unassigned</option>
                    {facultyList.map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.faculty_code} — {f.full_name}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>
            )}

            {tab !== "semesters" && (
              <div className="flex items-center gap-2 pt-1">
                <Switch
                  checked={Boolean(formState.is_active ?? true)}
                  onCheckedChange={(val) =>
                    setFormState((s) => ({ ...s, is_active: val }))
                  }
                  aria-label="Active status"
                />
                <Label>Active</Label>
              </div>
            )}

            <DialogFooter>
              <Button
                variant="outline"
                onClick={() => setDialogOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={saving}>
                {editingId ? "Save Changes" : "Create"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

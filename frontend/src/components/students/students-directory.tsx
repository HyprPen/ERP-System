"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  flexRender,
  getCoreRowModel,
  useReactTable,
  type ColumnDef,
} from "@tanstack/react-table";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  Archive,
  ArrowUpDown,
  Download,
  Edit2,
  Eye,
  Plus,
  Search,
  Upload,
} from "lucide-react";
import type { z } from "zod";
import {
  apiDownload,
  apiFetch,
  apiUpload,
  ApiError,
} from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { getStatusBadgeTone } from "@/lib/formatters";
import type {
  AcademicYear,
  Batch,
  Department,
  PageMeta,
  Program,
  Section,
  Semester,
  Student,
} from "@/lib/types";
import { studentFormSchema } from "@/lib/validators";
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

type StudentFormValues = z.infer<typeof studentFormSchema>;

export function StudentsDirectory() {
  const { hasPermission } = useAuth();
  const { toast } = useToast();

  const canCreate = hasPermission("students.create");
  const canUpdate = hasPermission("students.update");
  const canArchive = hasPermission("students.archive");
  const canImport = hasPermission("students.import");
  const canExport = hasPermission("students.export");

  const [students, setStudents] = useState<Student[]>([]);
  const [meta, setMeta] = useState<PageMeta | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters & sorting
  const [search, setSearch] = useState("");
  const debouncedSearch = useDebounce(search, 250);
  const [deptFilter, setDeptFilter] = useState("");
  const [progFilter, setProgFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [archivedFilter, setArchivedFilter] = useState("false");
  const [sortBy, setSortBy] = useState<"roll_number" | "full_name" | "student_uid" | "created_at">("roll_number");
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);

  // Academic refs
  const [departments, setDepartments] = useState<Department[]>([]);
  const [programs, setPrograms] = useState<Program[]>([]);
  const [academicYears, setAcademicYears] = useState<AcademicYear[]>([]);
  const [semesters, setSemesters] = useState<Semester[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [sections, setSections] = useState<Section[]>([]);

  // Form modal
  const [modalOpen, setModalOpen] = useState(false);
  const [editingStudent, setEditingStudent] = useState<Student | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  // Import modal
  const [importOpen, setImportOpen] = useState(false);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importing, setImporting] = useState(false);
  const [importError, setImportError] = useState<string | null>(null);
  const [importDetails, setImportDetails] = useState<Array<{ row?: number; errors?: string[] }>>([]);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<StudentFormValues>({
    resolver: zodResolver(studentFormSchema),
  });

  useEffect(() => {
    Promise.allSettled([
      apiFetch<Department[]>("/academic/departments", { params: { page_size: 200 } }),
      apiFetch<Program[]>("/academic/programs", { params: { page_size: 200 } }),
      apiFetch<AcademicYear[]>("/academic/academic-years", { params: { page_size: 100 } }),
      apiFetch<Semester[]>("/academic/semesters", { params: { page_size: 200 } }),
      apiFetch<Batch[]>("/academic/batches", { params: { page_size: 200 } }),
      apiFetch<Section[]>("/academic/sections", { params: { page_size: 200 } }),
    ]).then(([d, p, ay, sem, b, sec]) => {
      if (d.status === "fulfilled") setDepartments(d.value.data || []);
      if (p.status === "fulfilled") setPrograms(p.value.data || []);
      if (ay.status === "fulfilled") setAcademicYears(ay.value.data || []);
      if (sem.status === "fulfilled") setSemesters(sem.value.data || []);
      if (b.status === "fulfilled") setBatches(b.value.data || []);
      if (sec.status === "fulfilled") setSections(sec.value.data || []);
    });
  }, []);

  const loadStudents = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<Student[]>("/students", {
        params: {
          page,
          page_size: 20,
          search: debouncedSearch || undefined,
          department_id: deptFilter || undefined,
          program_id: progFilter || undefined,
          enrollment_status: statusFilter || undefined,
          is_archived: archivedFilter === "" ? undefined : archivedFilter === "true",
          sort_by: sortBy,
          sort_order: sortOrder,
        },
      });
      setStudents(res.data || []);
      setMeta(res.meta || null);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load student directory."
      );
      setStudents([]);
    } finally {
      setLoading(false);
    }
  }, [
    page,
    debouncedSearch,
    deptFilter,
    progFilter,
    statusFilter,
    archivedFilter,
    sortBy,
    sortOrder,
  ]);

  useEffect(() => {
    void loadStudents();
  }, [loadStudents]);

  const toggleSort = useCallback(
    (field: "roll_number" | "full_name" | "student_uid") => {
      if (sortBy === field) {
        setSortOrder((o) => (o === "asc" ? "desc" : "asc"));
      } else {
        setSortBy(field);
        setSortOrder("asc");
      }
      setPage(1);
    },
    [sortBy]
  );

  const openCreate = () => {
    setEditingStudent(null);
    setFormError(null);
    reset({
      student_uid: "",
      registration_number: "",
      roll_number: "",
      full_name: "",
      email: "",
      phone: "",
      date_of_birth: "",
      gender: "",
      department_id: departments[0]?.id || "",
      program_id: programs[0]?.id || "",
      academic_year_id: academicYears.find((a) => a.is_current)?.id || academicYears[0]?.id || "",
      current_semester_id: semesters.find((s) => s.status === "ACTIVE")?.id || semesters[0]?.id || "",
      batch_id: batches[0]?.id || "",
      section_id: sections[0]?.id || "",
      enrollment_status: "ACTIVE",
      admission_date: "",
    });
    setModalOpen(true);
  };

  const openEdit = useCallback(
    (s: Student) => {
      setEditingStudent(s);
      setFormError(null);
      reset({
        student_uid: s.student_uid,
        registration_number: s.registration_number,
        roll_number: s.roll_number,
        full_name: s.full_name,
        email: s.email,
        phone: s.phone || "",
        date_of_birth: s.date_of_birth || "",
        gender: s.gender || "",
        department_id: s.department_id,
        program_id: s.program_id,
        academic_year_id: s.academic_year_id,
        current_semester_id: s.current_semester_id,
        batch_id: s.batch_id,
        section_id: s.section_id || "",
        enrollment_status: s.enrollment_status,
        admission_date: s.admission_date || "",
      });
      setModalOpen(true);
    },
    [reset]
  );

  const onSubmitStudent = async (values: StudentFormValues) => {
    setFormError(null);
    try {
      const payload = {
        ...values,
        phone: values.phone || null,
        date_of_birth: values.date_of_birth || null,
        gender: values.gender || null,
        section_id: values.section_id || null,
        admission_date: values.admission_date || null,
      };
      if (editingStudent) {
        await apiFetch(`/students/${editingStudent.id}`, {
          method: "PATCH",
          body: payload,
        });
        toast({ title: "Student updated", variant: "success" });
      } else {
        await apiFetch("/students", {
          method: "POST",
          body: payload,
        });
        toast({ title: "Student created", variant: "success" });
      }
      setModalOpen(false);
      await loadStudents();
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message : "Unable to save student."
      );
    }
  };

  const handleArchive = useCallback(
    async (student: Student) => {
      try {
        await apiFetch(`/students/${student.id}/archive`, { method: "POST" });
        toast({ title: `${student.full_name} archived`, variant: "success" });
        await loadStudents();
      } catch (err) {
        toast({
          title: "Archive failed",
          description: err instanceof ApiError ? err.message : "Action failed",
          variant: "destructive",
        });
      }
    },
    [loadStudents, toast]
  );

  const handleExport = async (format: "csv" | "xlsx") => {
    try {
      await apiDownload("/students/export", `students_export.${format}`, {
        format,
        search: debouncedSearch || undefined,
        department_id: deptFilter || undefined,
        program_id: progFilter || undefined,
        enrollment_status: statusFilter || undefined,
        is_archived: archivedFilter === "" ? undefined : archivedFilter === "true",
      });
      toast({ title: `Exported ${format.toUpperCase()}`, variant: "success" });
    } catch (err) {
      toast({
        title: "Export failed",
        description: err instanceof ApiError ? err.message : "Download failed",
        variant: "destructive",
      });
    }
  };

  const handleImportSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!importFile) {
      setImportError("Please select a CSV or Excel file.");
      return;
    }
    setImporting(true);
    setImportError(null);
    setImportDetails([]);
    try {
      const fd = new FormData();
      fd.append("file", importFile);
      const res = await apiUpload<{ imported_count: number }>("/students/import", fd);
      toast({
        title: `Imported ${res.data.imported_count} student(s)`,
        variant: "success",
      });
      setImportOpen(false);
      setImportFile(null);
      await loadStudents();
    } catch (err) {
      if (err instanceof ApiError) {
        setImportError(err.message);
        if (Array.isArray(err.details)) {
          setImportDetails(err.details as Array<{ row?: number; errors?: string[] }>);
        }
      } else {
        setImportError("Import failed.");
      }
    } finally {
      setImporting(false);
    }
  };

  const columns = useMemo<ColumnDef<Student>[]>(
    () => [
      {
        accessorKey: "roll_number",
        header: () => (
          <button
            type="button"
            onClick={() => toggleSort("roll_number")}
            className="inline-flex items-center gap-1 hover:text-foreground"
          >
            Roll No <ArrowUpDown className="h-3 w-3" />
          </button>
        ),
        cell: ({ row }) => (
          <span className="font-mono text-xs font-semibold">
            {row.original.roll_number}
          </span>
        ),
      },
      {
        accessorKey: "full_name",
        header: () => (
          <button
            type="button"
            onClick={() => toggleSort("full_name")}
            className="inline-flex items-center gap-1 hover:text-foreground"
          >
            Student <ArrowUpDown className="h-3 w-3" />
          </button>
        ),
        cell: ({ row }) => (
          <div>
            <Link
              href={`/students/${row.original.id}`}
              className="font-medium text-foreground hover:text-primary hover:underline"
            >
              {row.original.full_name}
            </Link>
            <p className="text-xs text-muted-foreground">{row.original.email}</p>
          </div>
        ),
      },
      {
        accessorKey: "student_uid",
        header: () => (
          <button
            type="button"
            onClick={() => toggleSort("student_uid")}
            className="inline-flex items-center gap-1 hover:text-foreground"
          >
            UID / Reg No <ArrowUpDown className="h-3 w-3" />
          </button>
        ),
        cell: ({ row }) => (
          <div className="text-xs">
            <p className="font-medium">{row.original.student_uid}</p>
            <p className="text-muted-foreground">
              {row.original.registration_number}
            </p>
          </div>
        ),
      },
      {
        id: "program",
        header: "Program / Dept",
        cell: ({ row }) => (
          <div className="text-xs">
            <p className="font-medium">
              {row.original.program_name || row.original.department_code || "—"}
            </p>
            <p className="text-muted-foreground">
              {row.original.semester_name || ""} · Batch {row.original.batch_name || ""}
              {row.original.section_name ? ` (${row.original.section_name})` : ""}
            </p>
          </div>
        ),
      },
      {
        accessorKey: "enrollment_status",
        header: "Status",
        cell: ({ row }) => (
          <Badge variant={getStatusBadgeTone(row.original.enrollment_status)}>
            {row.original.enrollment_status}
          </Badge>
        ),
      },
      {
        id: "actions",
        header: () => <span className="block text-right">Actions</span>,
        cell: ({ row }) => (
          <div className="flex items-center justify-end gap-1">
            <Link href={`/students/${row.original.id}`}>
              <Button variant="ghost" size="sm">
                <Eye className="h-3.5 w-3.5" />
                View
              </Button>
            </Link>
            {canUpdate && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => openEdit(row.original)}
              >
                <Edit2 className="h-3.5 w-3.5" />
                Edit
              </Button>
            )}
            {canArchive && !row.original.is_archived && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => void handleArchive(row.original)}
              >
                <Archive className="h-3.5 w-3.5" />
                Archive
              </Button>
            )}
          </div>
        ),
      },
    ],
    [canArchive, canUpdate, handleArchive, openEdit, toggleSort]
  );

  const table = useReactTable({
    data: students,
    columns,
    getCoreRowModel: getCoreRowModel(),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Student Directory</h1>
          <p className="text-sm text-muted-foreground">
            Search, filter, import, export, and manage enrolled students and progression history.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {canExport && (
            <>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void handleExport("csv")}
              >
                <Download className="h-4 w-4" />
                Export CSV
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void handleExport("xlsx")}
              >
                <Download className="h-4 w-4" />
                Export Excel
              </Button>
            </>
          )}
          {canImport && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setImportError(null);
                setImportDetails([]);
                setImportFile(null);
                setImportOpen(true);
              }}
            >
              <Upload className="h-4 w-4" />
              Import CSV/Excel
            </Button>
          )}
          {canCreate && (
            <Button size="sm" onClick={openCreate}>
              <Plus className="h-4 w-4" />
              Add Student
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardHeader className="pb-3">
          <div className="grid gap-3 md:grid-cols-5">
            <div className="relative md:col-span-2">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search name, roll no, UID, email..."
                className="pl-8"
              />
            </div>
            <Select
              aria-label="Filter by department"
              value={deptFilter}
              onChange={(e) => {
                setDeptFilter(e.target.value);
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
            <Select
              aria-label="Filter by program"
              value={progFilter}
              onChange={(e) => {
                setProgFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Programs</option>
              {programs.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.code}
                </option>
              ))}
            </Select>
            <div className="flex gap-2">
              <Select
                aria-label="Filter by enrollment status"
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All Statuses</option>
                <option value="ACTIVE">ACTIVE</option>
                <option value="PROBATION">PROBATION</option>
                <option value="GRADUATED">GRADUATED</option>
                <option value="SUSPENDED">SUSPENDED</option>
                <option value="ARCHIVED">ARCHIVED</option>
              </Select>
              <Select
                aria-label="Archived visibility"
                value={archivedFilter}
                onChange={(e) => {
                  setArchivedFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="false">Active Only</option>
                <option value="true">Archived Only</option>
                <option value="">All Records</option>
              </Select>
            </div>
          </div>
        </CardHeader>

        <CardContent>
          {error && (
            <Alert variant="destructive" className="mb-4">
              {error}
            </Alert>
          )}

          {loading ? (
            <div className="space-y-2">
              {Array.from({ length: 6 }).map((_, idx) => (
                <Skeleton key={idx} className="h-12 w-full" />
              ))}
            </div>
          ) : students.length === 0 ? (
            <div className="py-10 text-center text-sm text-muted-foreground">
              No student records match the selected filters.
            </div>
          ) : (
            <Table>
              <TableHeader>
                {table.getHeaderGroups().map((hg) => (
                  <TableRow key={hg.id}>
                    {hg.headers.map((header) => (
                      <TableHead key={header.id}>
                        {header.isPlaceholder
                          ? null
                          : flexRender(
                              header.column.columnDef.header,
                              header.getContext()
                            )}
                      </TableHead>
                    ))}
                  </TableRow>
                ))}
              </TableHeader>
              <TableBody>
                {table.getRowModel().rows.map((row) => (
                  <TableRow key={row.id}>
                    {row.getVisibleCells().map((cell) => (
                      <TableCell key={cell.id}>
                        {flexRender(
                          cell.column.columnDef.cell,
                          cell.getContext()
                        )}
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}

          {meta && (
            <div className="mt-4 flex items-center justify-between text-xs text-muted-foreground">
              <span>
                Showing page {meta.page} of {meta.total_pages} ({meta.total} students)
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

      {/* Create / Edit Student Modal */}
      <Dialog open={modalOpen} onOpenChange={setModalOpen}>
        <DialogContent className="max-w-2xl" onClose={() => setModalOpen(false)}>
          <DialogHeader>
            <DialogTitle>
              {editingStudent ? `Edit ${editingStudent.full_name}` : "Add New Student"}
            </DialogTitle>
            <DialogDescription>
              Academic identity and enrollment metadata are validated server-side.
            </DialogDescription>
          </DialogHeader>
          {formError && (
            <Alert variant="destructive" className="mt-3">
              {formError}
            </Alert>
          )}
          <form onSubmit={handleSubmit(onSubmitStudent)} className="mt-4 space-y-3">
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="space-y-1">
                <Label>Student UID</Label>
                <Input disabled={Boolean(editingStudent)} {...register("student_uid")} />
                {errors.student_uid && (
                  <p className="text-xs text-rose-600">{errors.student_uid.message}</p>
                )}
              </div>
              <div className="space-y-1">
                <Label>Registration No</Label>
                <Input
                  disabled={Boolean(editingStudent)}
                  {...register("registration_number")}
                />
                {errors.registration_number && (
                  <p className="text-xs text-rose-600">
                    {errors.registration_number.message}
                  </p>
                )}
              </div>
              <div className="space-y-1">
                <Label>Roll Number</Label>
                <Input {...register("roll_number")} />
                {errors.roll_number && (
                  <p className="text-xs text-rose-600">{errors.roll_number.message}</p>
                )}
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div className="space-y-1">
                <Label>Full Name</Label>
                <Input {...register("full_name")} />
                {errors.full_name && (
                  <p className="text-xs text-rose-600">{errors.full_name.message}</p>
                )}
              </div>
              <div className="space-y-1">
                <Label>Email</Label>
                <Input type="email" {...register("email")} />
                {errors.email && (
                  <p className="text-xs text-rose-600">{errors.email.message}</p>
                )}
              </div>
              <div className="space-y-1">
                <Label>Phone</Label>
                <Input {...register("phone")} />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div className="space-y-1">
                <Label>Department</Label>
                <Select {...register("department_id")}>
                  {departments.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.code} — {d.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Program</Label>
                <Select {...register("program_id")}>
                  {programs.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.code} — {p.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Academic Year</Label>
                <Select {...register("academic_year_id")}>
                  {academicYears.map((ay) => (
                    <option key={ay.id} value={ay.id}>
                      {ay.name}
                    </option>
                  ))}
                </Select>
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-4">
              <div className="space-y-1">
                <Label>Semester</Label>
                <Select {...register("current_semester_id")}>
                  {semesters.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Batch</Label>
                <Select {...register("batch_id")}>
                  {batches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Section</Label>
                <Select {...register("section_id")}>
                  <option value="">None</option>
                  {sections.map((sec) => (
                    <option key={sec.id} value={sec.id}>
                      {sec.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Status</Label>
                <Select {...register("enrollment_status")}>
                  <option value="ACTIVE">ACTIVE</option>
                  <option value="PROBATION">PROBATION</option>
                  <option value="GRADUATED">GRADUATED</option>
                  <option value="SUSPENDED">SUSPENDED</option>
                  <option value="ARCHIVED">ARCHIVED</option>
                </Select>
              </div>
            </div>

            <DialogFooter>
              <Button variant="outline" onClick={() => setModalOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={isSubmitting}>
                {editingStudent ? "Save Changes" : "Create Student"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Bulk Import Modal */}
      <Dialog open={importOpen} onOpenChange={setImportOpen}>
        <DialogContent onClose={() => setImportOpen(false)}>
          <DialogHeader>
            <DialogTitle>Bulk Import Students</DialogTitle>
            <DialogDescription>
              Upload a `.csv`, `.xlsx`, or `.xls` file with columns: `student_uid`,
              `registration_number`, `roll_number`, `full_name`, `email`,
              `department_code`, `program_code`, `academic_year_code`,
              `semester_number`, `batch_name`, `section_name`.
            </DialogDescription>
          </DialogHeader>

          {importError && (
            <Alert variant="destructive" className="mt-3" title="Validation Error">
              <p>{importError}</p>
              {importDetails.length > 0 && (
                <ul className="mt-2 list-disc pl-4 text-xs">
                  {importDetails.slice(0, 8).map((d, i) => (
                    <li key={i}>
                      {d.row ? `Row ${d.row}: ` : ""}
                      {(d.errors || []).join("; ")}
                    </li>
                  ))}
                </ul>
              )}
            </Alert>
          )}

          <form onSubmit={handleImportSubmit} className="mt-4 space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="student_import_file">Select File</Label>
              <Input
                id="student_import_file"
                type="file"
                accept=".csv,.xlsx,.xls"
                onChange={(e) => setImportFile(e.target.files?.[0] || null)}
              />
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setImportOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={importing}>
                Upload & Import
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

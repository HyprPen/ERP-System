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
import type { Department, FacultyMember, PageMeta } from "@/lib/types";
import { facultyFormSchema } from "@/lib/validators";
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

type FacultyFormValues = z.infer<typeof facultyFormSchema>;

export function FacultyDirectory() {
  const { hasPermission } = useAuth();
  const { toast } = useToast();

  const canCreate = hasPermission("faculty.create");
  const canUpdate = hasPermission("faculty.update");
  const canArchive = hasPermission("faculty.archive");
  const canImport = hasPermission("faculty.import");
  const canExport = hasPermission("faculty.export");

  const [faculty, setFaculty] = useState<FacultyMember[]>([]);
  const [meta, setMeta] = useState<PageMeta | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const debouncedSearch = useDebounce(search, 250);
  const [deptFilter, setDeptFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [archivedFilter, setArchivedFilter] = useState("false");
  const [sortBy, setSortBy] = useState<"faculty_code" | "full_name">("faculty_code");
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);

  const [departments, setDepartments] = useState<Department[]>([]);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<FacultyMember | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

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
  } = useForm<FacultyFormValues>({
    resolver: zodResolver(facultyFormSchema),
  });

  useEffect(() => {
    apiFetch<Department[]>("/academic/departments", { params: { page_size: 200 } })
      .then((res) => setDepartments(res.data || []))
      .catch(() => setDepartments([]));
  }, []);

  const loadFaculty = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<FacultyMember[]>("/faculty", {
        params: {
          page,
          page_size: 20,
          search: debouncedSearch || undefined,
          department_id: deptFilter || undefined,
          account_status: statusFilter || undefined,
          is_archived: archivedFilter === "" ? undefined : archivedFilter === "true",
          sort_by: sortBy,
          sort_order: sortOrder,
        },
      });
      setFaculty(res.data || []);
      setMeta(res.meta || null);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load faculty directory."
      );
      setFaculty([]);
    } finally {
      setLoading(false);
    }
  }, [page, debouncedSearch, deptFilter, statusFilter, archivedFilter, sortBy, sortOrder]);

  useEffect(() => {
    void loadFaculty();
  }, [loadFaculty]);

  const toggleSort = useCallback(
    (field: "faculty_code" | "full_name") => {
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
    setEditing(null);
    setFormError(null);
    reset({
      faculty_code: "",
      full_name: "",
      email: "",
      phone: "",
      department_id: departments[0]?.id || "",
      designation: "Assistant Professor",
      qualification: "",
      account_status: "ACTIVE",
    });
    setModalOpen(true);
  };

  const openEdit = useCallback(
    (f: FacultyMember) => {
      setEditing(f);
      setFormError(null);
      reset({
        faculty_code: f.faculty_code,
        full_name: f.full_name,
        email: f.email,
        phone: f.phone || "",
        department_id: f.department_id,
        designation: f.designation,
        qualification: f.qualification || "",
        account_status: f.account_status,
      });
      setModalOpen(true);
    },
    [reset]
  );

  const onSubmitFaculty = async (values: FacultyFormValues) => {
    setFormError(null);
    try {
      const payload = {
        ...values,
        phone: values.phone || null,
        qualification: values.qualification || null,
      };
      if (editing) {
        await apiFetch(`/faculty/${editing.id}`, {
          method: "PATCH",
          body: payload,
        });
        toast({ title: "Faculty updated", variant: "success" });
      } else {
        await apiFetch("/faculty", { method: "POST", body: payload });
        toast({ title: "Faculty created", variant: "success" });
      }
      setModalOpen(false);
      await loadFaculty();
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message : "Unable to save faculty member."
      );
    }
  };

  const handleArchive = useCallback(
    async (f: FacultyMember) => {
      try {
        await apiFetch(`/faculty/${f.id}/archive`, { method: "POST" });
        toast({ title: `${f.full_name} archived`, variant: "success" });
        await loadFaculty();
      } catch (err) {
        toast({
          title: "Archive failed",
          description: err instanceof ApiError ? err.message : "Action failed",
          variant: "destructive",
        });
      }
    },
    [loadFaculty, toast]
  );

  const handleExport = async (format: "csv" | "xlsx") => {
    try {
      await apiDownload("/faculty/export", `faculty_export.${format}`, {
        format,
        search: debouncedSearch || undefined,
        department_id: deptFilter || undefined,
        account_status: statusFilter || undefined,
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
      setImportError("Please select a file.");
      return;
    }
    setImporting(true);
    setImportError(null);
    setImportDetails([]);
    try {
      const fd = new FormData();
      fd.append("file", importFile);
      const res = await apiUpload<{ imported_count: number }>("/faculty/import", fd);
      toast({
        title: `Imported ${res.data.imported_count} faculty record(s)`,
        variant: "success",
      });
      setImportOpen(false);
      setImportFile(null);
      await loadFaculty();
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

  const columns = useMemo<ColumnDef<FacultyMember>[]>(
    () => [
      {
        accessorKey: "faculty_code",
        header: () => (
          <button
            type="button"
            onClick={() => toggleSort("faculty_code")}
            className="inline-flex items-center gap-1 hover:text-foreground"
          >
            Code <ArrowUpDown className="h-3 w-3" />
          </button>
        ),
        cell: ({ row }) => (
          <span className="font-mono text-xs font-semibold">
            {row.original.faculty_code}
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
            Faculty Member <ArrowUpDown className="h-3 w-3" />
          </button>
        ),
        cell: ({ row }) => (
          <div>
            <Link
              href={`/faculty/${row.original.id}`}
              className="font-medium text-foreground hover:text-primary hover:underline"
            >
              {row.original.full_name}
            </Link>
            <p className="text-xs text-muted-foreground">{row.original.email}</p>
          </div>
        ),
      },
      {
        accessorKey: "designation",
        header: "Designation",
        cell: ({ row }) => (
          <div className="text-xs">
            <p className="font-medium">{row.original.designation}</p>
            <p className="text-muted-foreground">
              {row.original.qualification || "—"}
            </p>
          </div>
        ),
      },
      {
        id: "department",
        header: "Department",
        cell: ({ row }) => (
          <span className="text-xs font-medium">
            {row.original.department_code || row.original.department_name || "—"}
          </span>
        ),
      },
      {
        accessorKey: "account_status",
        header: "Status",
        cell: ({ row }) => (
          <Badge variant={getStatusBadgeTone(row.original.account_status)}>
            {row.original.account_status}
          </Badge>
        ),
      },
      {
        id: "actions",
        header: () => <span className="block text-right">Actions</span>,
        cell: ({ row }) => (
          <div className="flex items-center justify-end gap-1">
            <Link href={`/faculty/${row.original.id}`}>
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
    data: faculty,
    columns,
    getCoreRowModel: getCoreRowModel(),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Faculty Directory</h1>
          <p className="text-sm text-muted-foreground">
            Manage faculty members, designations, department scopes, and course assignments.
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
              Add Faculty
            </Button>
          )}
        </div>
      </div>

      <Card>
        <CardHeader className="pb-3">
          <div className="grid gap-3 md:grid-cols-4">
            <div className="relative md:col-span-2">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search faculty name, code, email, designation..."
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
            <div className="flex gap-2">
              <Select
                aria-label="Filter by status"
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All Statuses</option>
                <option value="ACTIVE">ACTIVE</option>
                <option value="INACTIVE">INACTIVE</option>
                <option value="ARCHIVED">ARCHIVED</option>
              </Select>
              <Select
                aria-label="Archived filter"
                value={archivedFilter}
                onChange={(e) => {
                  setArchivedFilter(e.target.value);
                  setPage(1);
                }}
              >
                <option value="false">Active Only</option>
                <option value="true">Archived</option>
                <option value="">All</option>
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
              {Array.from({ length: 5 }).map((_, idx) => (
                <Skeleton key={idx} className="h-12 w-full" />
              ))}
            </div>
          ) : faculty.length === 0 ? (
            <div className="py-10 text-center text-sm text-muted-foreground">
              No faculty records found.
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

      {/* Create / Edit Modal */}
      <Dialog open={modalOpen} onOpenChange={setModalOpen}>
        <DialogContent onClose={() => setModalOpen(false)}>
          <DialogHeader>
            <DialogTitle>
              {editing ? `Edit ${editing.full_name}` : "Add Faculty Member"}
            </DialogTitle>
            <DialogDescription>
              Faculty records can be assigned to course offerings and exam components.
            </DialogDescription>
          </DialogHeader>
          {formError && (
            <Alert variant="destructive" className="mt-3">
              {formError}
            </Alert>
          )}
          <form onSubmit={handleSubmit(onSubmitFaculty)} className="mt-4 space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label>Faculty Code</Label>
                <Input disabled={Boolean(editing)} {...register("faculty_code")} />
                {errors.faculty_code && (
                  <p className="text-xs text-rose-600">{errors.faculty_code.message}</p>
                )}
              </div>
              <div className="space-y-1">
                <Label>Full Name</Label>
                <Input {...register("full_name")} />
                {errors.full_name && (
                  <p className="text-xs text-rose-600">{errors.full_name.message}</p>
                )}
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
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

            <div className="grid gap-3 sm:grid-cols-2">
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
                <Label>Designation</Label>
                <Input {...register("designation")} />
                {errors.designation && (
                  <p className="text-xs text-rose-600">{errors.designation.message}</p>
                )}
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label>Qualification</Label>
                <Input {...register("qualification")} />
              </div>
              <div className="space-y-1">
                <Label>Status</Label>
                <Select {...register("account_status")}>
                  <option value="ACTIVE">ACTIVE</option>
                  <option value="INACTIVE">INACTIVE</option>
                  <option value="ARCHIVED">ARCHIVED</option>
                </Select>
              </div>
            </div>

            <DialogFooter>
              <Button variant="outline" onClick={() => setModalOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={isSubmitting}>
                {editing ? "Save Changes" : "Create Faculty"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Bulk Import Modal */}
      <Dialog open={importOpen} onOpenChange={setImportOpen}>
        <DialogContent onClose={() => setImportOpen(false)}>
          <DialogHeader>
            <DialogTitle>Bulk Import Faculty</DialogTitle>
            <DialogDescription>
              Upload `.csv`, `.xlsx`, or `.xls` with columns: `faculty_code`,
              `full_name`, `email`, `department_code`, `designation`, plus
              optional `phone`, `qualification`.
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
              <Label htmlFor="faculty_import_file">Select File</Label>
              <Input
                id="faculty_import_file"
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

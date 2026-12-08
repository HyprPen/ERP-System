"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Camera,
  CheckCircle2,
  Plus,
  Trash2,
  UserPlus,
} from "lucide-react";
import { apiFetch, apiUpload, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { formatDate, getStatusBadgeTone } from "@/lib/formatters";
import type {
  AcademicYear,
  Batch,
  Program,
  Section,
  Semester,
  Student,
  StudentAcademicHistoryItem,
  StudentGuardian,
} from "@/lib/types";
import { useToast } from "@/hooks/use-toast";
import { Alert } from "@/components/ui/alert";
import { Avatar } from "@/components/ui/avatar";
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

export function StudentDetail({ studentId }: { studentId: string }) {
  const { hasPermission, isSuperAdmin, hasRole } = useAuth();
  const { toast } = useToast();
  const canUpdate = hasPermission("students.update");
  const canReadResults = hasPermission("results.read");
  const isAdmin = isSuperAdmin || hasRole("College Administrator");

  const [student, setStudent] = useState<Student | null>(null);
  const [history, setHistory] = useState<StudentAcademicHistoryItem[]>([]);
  const [guardians, setGuardians] = useState<StudentGuardian[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [photoBust, setPhotoBust] = useState(0);

  // Refs for progression dialog
  const [academicYears, setAcademicYears] = useState<AcademicYear[]>([]);
  const [semesters, setSemesters] = useState<Semester[]>([]);
  const [programs, setPrograms] = useState<Program[]>([]);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [sections, setSections] = useState<Section[]>([]);

  // Progression dialog
  const [progOpen, setProgOpen] = useState(false);
  const [progAy, setProgAy] = useState("");
  const [progSem, setProgSem] = useState("");
  const [progStatus, setProgStatus] = useState("PROMOTED");
  const [progRemarks, setProgRemarks] = useState("");
  const [savingProg, setSavingProg] = useState(false);

  // Guardian dialog
  const [guardOpen, setGuardOpen] = useState(false);
  const [guardianProfileId, setGuardianProfileId] = useState("");
  const [relationship, setRelationship] = useState<"FATHER" | "MOTHER" | "GUARDIAN">("GUARDIAN");
  const [savingGuard, setSavingGuard] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sRes, hRes, gRes] = await Promise.all([
        apiFetch<Student>(`/students/${studentId}`),
        apiFetch<StudentAcademicHistoryItem[]>(`/students/${studentId}/history`),
        apiFetch<StudentGuardian[]>(`/students/${studentId}/guardians`),
      ]);
      setStudent(sRes.data);
      setHistory(hRes.data || []);
      setGuardians(gRes.data || []);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load student details."
      );
    } finally {
      setLoading(false);
    }
  }, [studentId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!canUpdate) return;
    Promise.allSettled([
      apiFetch<AcademicYear[]>("/academic/academic-years", { params: { page_size: 100 } }),
      apiFetch<Semester[]>("/academic/semesters", { params: { page_size: 200 } }),
      apiFetch<Program[]>("/academic/programs", { params: { page_size: 200 } }),
      apiFetch<Batch[]>("/academic/batches", { params: { page_size: 200 } }),
      apiFetch<Section[]>("/academic/sections", { params: { page_size: 200 } }),
    ]).then(([ay, sem, prog, b, sec]) => {
      if (ay.status === "fulfilled") setAcademicYears(ay.value.data || []);
      if (sem.status === "fulfilled") setSemesters(sem.value.data || []);
      if (prog.status === "fulfilled") setPrograms(prog.value.data || []);
      if (b.status === "fulfilled") setBatches(b.value.data || []);
      if (sec.status === "fulfilled") setSections(sec.value.data || []);
    });
  }, [canUpdate]);

  const handlePhotoUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const fd = new FormData();
      fd.append("file", file);
      await apiUpload(`/students/${studentId}/photo`, fd);
      setPhotoBust(Date.now());
      toast({ title: "Student photograph updated", variant: "success" });
      await loadAll();
    } catch (err) {
      toast({
        title: "Photo upload failed",
        description: err instanceof ApiError ? err.message : "Upload error",
        variant: "destructive",
      });
    }
  };

  const handleRecordProgression = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingProg(true);
    try {
      await apiFetch(`/students/${studentId}/progression`, {
        method: "POST",
        body: {
          academic_year_id: progAy,
          semester_id: progSem,
          progression_status: progStatus,
          remarks: progRemarks || null,
        },
      });
      toast({ title: "Progression recorded", variant: "success" });
      setProgOpen(false);
      await loadAll();
    } catch (err) {
      toast({
        title: "Progression failed",
        description: err instanceof ApiError ? err.message : "Save failed",
        variant: "destructive",
      });
    } finally {
      setSavingProg(false);
    }
  };

  const handleAddGuardian = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingGuard(true);
    try {
      await apiFetch(`/students/${studentId}/guardians`, {
        method: "POST",
        body: {
          guardian_profile_id: guardianProfileId.trim(),
          relationship,
          is_verified: true,
        },
      });
      toast({ title: "Guardian linked", variant: "success" });
      setGuardOpen(false);
      setGuardianProfileId("");
      await loadAll();
    } catch (err) {
      toast({
        title: "Guardian link failed",
        description: err instanceof ApiError ? err.message : "Save failed",
        variant: "destructive",
      });
    } finally {
      setSavingGuard(false);
    }
  };

  const handleVerifyGuardian = async (link: StudentGuardian) => {
    try {
      await apiFetch(`/students/${studentId}/guardians/${link.id}`, {
        method: "PATCH",
        body: { is_verified: !link.is_verified },
      });
      toast({ title: "Guardian verification updated", variant: "success" });
      await loadAll();
    } catch (err) {
      toast({
        title: "Update failed",
        description: err instanceof ApiError ? err.message : "Action failed",
        variant: "destructive",
      });
    }
  };

  const handleRemoveGuardian = async (linkId: string) => {
    try {
      await apiFetch(`/students/${studentId}/guardians/${linkId}`, {
        method: "DELETE",
      });
      toast({ title: "Guardian link removed", variant: "success" });
      await loadAll();
    } catch (err) {
      toast({
        title: "Removal failed",
        description: err instanceof ApiError ? err.message : "Action failed",
        variant: "destructive",
      });
    }
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-44 w-full rounded-xl" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    );
  }

  if (error || !student) {
    return (
      <div className="space-y-4">
        <Link
          href="/students"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Students
        </Link>
        <Alert variant="destructive">{error || "Student record not found."}</Alert>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/students"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Student Directory
        </Link>
        <div className="flex gap-2">
          {canReadResults && (
            <Link href={`/results?student_id=${student.id}`}>
              <Button variant="outline" size="sm">
                View Academic Results
              </Button>
            </Link>
          )}
        </div>
      </div>

      {/* Student Profile Card */}
      <Card>
        <CardContent className="flex flex-col gap-6 p-6 sm:flex-row sm:items-center">
          <div className="flex flex-col items-center gap-2">
            <Avatar
              src={
                student.photo_file_id
                  ? `/api/v1/students/${student.id}/photo?v=${photoBust}`
                  : null
              }
              name={student.full_name}
              className="h-24 w-24 text-xl"
            />
            {canUpdate && (
              <label className="inline-flex cursor-pointer items-center gap-1 text-xs font-medium text-primary hover:underline">
                <Camera className="h-3.5 w-3.5" />
                Upload Photo
                <input
                  type="file"
                  accept=".png,.jpg,.jpeg,.webp"
                  onChange={handlePhotoUpload}
                  className="hidden"
                />
              </label>
            )}
          </div>

          <div className="flex-1 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-bold">{student.full_name}</h1>
              <Badge variant={getStatusBadgeTone(student.enrollment_status)}>
                {student.enrollment_status}
              </Badge>
            </div>
            <div className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <span className="text-muted-foreground">Student UID: </span>
                <span className="font-mono font-medium">{student.student_uid}</span>
              </div>
              <div>
                <span className="text-muted-foreground">Reg. No: </span>
                <span className="font-mono font-medium">
                  {student.registration_number}
                </span>
              </div>
              <div>
                <span className="text-muted-foreground">Roll No: </span>
                <span className="font-mono font-medium">{student.roll_number}</span>
              </div>
              <div>
                <span className="text-muted-foreground">Email: </span>
                <span>{student.email}</span>
              </div>
              <div>
                <span className="text-muted-foreground">Department: </span>
                <span>{student.department_name || student.department_code}</span>
              </div>
              <div>
                <span className="text-muted-foreground">Program: </span>
                <span>{student.program_name}</span>
              </div>
              <div>
                <span className="text-muted-foreground">Session / Sem: </span>
                <span>
                  {student.academic_year_name} · {student.semester_name}
                </span>
              </div>
              <div>
                <span className="text-muted-foreground">Batch / Section: </span>
                <span>
                  {student.batch_name}
                  {student.section_name ? ` · Sec ${student.section_name}` : ""}
                </span>
              </div>
              <div>
                <span className="text-muted-foreground">Admission Date: </span>
                <span>{formatDate(student.admission_date)}</span>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Academic Progression History */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle>Academic Progression History</CardTitle>
            <CardDescription>
              Historical enrollments, semester promotions, and academic status changes.
            </CardDescription>
          </div>
          {canUpdate && (
            <Button
              size="sm"
              onClick={() => {
                setProgAy(student.academic_year_id || academicYears[0]?.id || "");
                setProgSem(student.current_semester_id || semesters[0]?.id || "");
                setProgStatus("PROMOTED");
                setProgRemarks("");
                setProgOpen(true);
              }}
            >
              <Plus className="h-4 w-4" />
              Record Progression
            </Button>
          )}
        </CardHeader>
        <CardContent>
          {history.length === 0 ? (
            <p className="py-4 text-sm text-muted-foreground">
              No academic progression records logged yet.
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Academic Year</TableHead>
                  <TableHead>Semester</TableHead>
                  <TableHead>Program / Batch</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Remarks</TableHead>
                  <TableHead>Recorded On</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {history.map((h) => (
                  <TableRow key={h.id}>
                    <TableCell>{h.academic_year_name || "—"}</TableCell>
                    <TableCell>{h.semester_name || "—"}</TableCell>
                    <TableCell className="text-xs">
                      {h.program_name || programs.find((p) => p.id === h.program_id)?.code || "—"} ·{" "}
                      {h.batch_name || batches.find((b) => b.id === h.batch_id)?.name || "—"}
                      {h.section_name || sections.find((s) => s.id === h.section_id)?.name
                        ? ` (${h.section_name || sections.find((s) => s.id === h.section_id)?.name})`
                        : ""}
                    </TableCell>
                    <TableCell>
                      <Badge variant={getStatusBadgeTone(h.progression_status)}>
                        {h.progression_status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-xs text-muted-foreground">
                      {h.remarks || "—"}
                    </TableCell>
                    <TableCell className="text-xs">{formatDate(h.created_at)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {/* Guardians */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle>Linked Guardians</CardTitle>
            <CardDescription>
              Verified parents/guardians authorized to view this student&apos;s published results.
            </CardDescription>
          </div>
          {isAdmin && (
            <Button size="sm" variant="outline" onClick={() => setGuardOpen(true)}>
              <UserPlus className="h-4 w-4" />
              Link Guardian
            </Button>
          )}
        </CardHeader>
        <CardContent>
          {guardians.length === 0 ? (
            <p className="py-4 text-sm text-muted-foreground">
              No guardians linked to this student.
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Name</TableHead>
                  <TableHead>Email</TableHead>
                  <TableHead>Relationship</TableHead>
                  <TableHead>Verified</TableHead>
                  {isAdmin && <TableHead className="text-right">Actions</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {guardians.map((g) => (
                  <TableRow key={g.id}>
                    <TableCell className="font-medium">
                      {g.guardian_name || g.guardian_profile_id}
                    </TableCell>
                    <TableCell className="text-xs">{g.guardian_email || "—"}</TableCell>
                    <TableCell>
                      <Badge variant="outline">{g.relationship}</Badge>
                    </TableCell>
                    <TableCell>
                      <Badge variant={g.is_verified ? "success" : "warning"}>
                        {g.is_verified ? "VERIFIED" : "PENDING"}
                      </Badge>
                    </TableCell>
                    {isAdmin && (
                      <TableCell className="text-right">
                        <div className="flex justify-end gap-1">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => void handleVerifyGuardian(g)}
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            {g.is_verified ? "Unverify" : "Verify"}
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => void handleRemoveGuardian(g.id)}
                          >
                            <Trash2 className="h-3.5 w-3.5 text-rose-600" />
                            Remove
                          </Button>
                        </div>
                      </TableCell>
                    )}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {/* Progression Dialog */}
      <Dialog open={progOpen} onOpenChange={setProgOpen}>
        <DialogContent onClose={() => setProgOpen(false)}>
          <DialogHeader>
            <DialogTitle>Record Academic Progression</DialogTitle>
            <DialogDescription>
              Updates current semester/session and appends an immutable progression entry.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleRecordProgression} className="mt-4 space-y-3">
            <div className="space-y-1">
              <Label>Academic Year</Label>
              <Select value={progAy} onChange={(e) => setProgAy(e.target.value)}>
                {academicYears.map((ay) => (
                  <option key={ay.id} value={ay.id}>
                    {ay.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1">
              <Label>Semester</Label>
              <Select value={progSem} onChange={(e) => setProgSem(e.target.value)}>
                {semesters.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1">
              <Label>Progression Status</Label>
              <Select
                value={progStatus}
                onChange={(e) => setProgStatus(e.target.value)}
              >
                <option value="ENROLLED">ENROLLED</option>
                <option value="PROMOTED">PROMOTED</option>
                <option value="DETAINED">DETAINED</option>
                <option value="GRADUATED">GRADUATED</option>
                <option value="WITHDRAWN">WITHDRAWN</option>
              </Select>
            </div>
            <div className="space-y-1">
              <Label>Remarks</Label>
              <Input
                value={progRemarks}
                onChange={(e) => setProgRemarks(e.target.value)}
                placeholder="Promoted to next semester"
              />
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setProgOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={savingProg}>
                Save Progression
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Link Guardian Dialog */}
      <Dialog open={guardOpen} onOpenChange={setGuardOpen}>
        <DialogContent onClose={() => setGuardOpen(false)}>
          <DialogHeader>
            <DialogTitle>Link Guardian Profile</DialogTitle>
            <DialogDescription>
              Enter the Guardian user&apos;s Profile UUID to establish a verified link.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleAddGuardian} className="mt-4 space-y-3">
            <div className="space-y-1">
              <Label>Guardian Profile UUID</Label>
              <Input
                required
                value={guardianProfileId}
                onChange={(e) => setGuardianProfileId(e.target.value)}
                placeholder="30000000-0000-4000-8000-000000000010"
              />
            </div>
            <div className="space-y-1">
              <Label>Relationship</Label>
              <Select
                value={relationship}
                onChange={(e) =>
                  setRelationship(
                    e.target.value as "FATHER" | "MOTHER" | "GUARDIAN"
                  )
                }
              >
                <option value="FATHER">FATHER</option>
                <option value="MOTHER">MOTHER</option>
                <option value="GUARDIAN">GUARDIAN</option>
              </Select>
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setGuardOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={savingGuard}>
                Link Guardian
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

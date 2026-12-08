"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, BookOpen, Plus } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { getStatusBadgeTone } from "@/lib/formatters";
import type { CourseOffering, FacultyMember } from "@/lib/types";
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

interface FacultyAssignmentItem {
  course_offering_id: string;
  course_code?: string | null;
  course_title?: string | null;
  credits?: number | null;
  department_code?: string | null;
  program_code?: string | null;
  academic_year_name?: string | null;
  semester_name?: string | null;
  batch_name?: string | null;
  section_name?: string | null;
  is_active: boolean;
}

export function FacultyDetail({ facultyId }: { facultyId: string }) {
  const { hasPermission } = useAuth();
  const { toast } = useToast();
  const canUpdate = hasPermission("faculty.update");

  const [faculty, setFaculty] = useState<FacultyMember | null>(null);
  const [assignments, setAssignments] = useState<FacultyAssignmentItem[]>([]);
  const [offerings, setOfferings] = useState<CourseOffering[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [assignOpen, setAssignOpen] = useState(false);
  const [selectedOfferingId, setSelectedOfferingId] = useState("");
  const [assigning, setAssigning] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [fRes, aRes] = await Promise.all([
        apiFetch<FacultyMember>(`/faculty/${facultyId}`),
        apiFetch<FacultyAssignmentItem[]>(`/faculty/${facultyId}/assignments`),
      ]);
      setFaculty(fRes.data);
      setAssignments(aRes.data || []);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load faculty record."
      );
    } finally {
      setLoading(false);
    }
  }, [facultyId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    if (!canUpdate) return;
    apiFetch<CourseOffering[]>("/academic/course-offerings", {
      params: { page_size: 200 },
    })
      .then((res) => {
        setOfferings(res.data || []);
        if (res.data?.[0]) setSelectedOfferingId(res.data[0].id);
      })
      .catch(() => setOfferings([]));
  }, [canUpdate]);

  const handleAssignOffering = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedOfferingId) return;
    setAssigning(true);
    try {
      await apiFetch(`/faculty/${facultyId}/assignments`, {
        method: "POST",
        body: { course_offering_id: selectedOfferingId },
      });
      toast({ title: "Course offering assigned", variant: "success" });
      setAssignOpen(false);
      await loadData();
    } catch (err) {
      toast({
        title: "Assignment failed",
        description: err instanceof ApiError ? err.message : "Action failed",
        variant: "destructive",
      });
    } finally {
      setAssigning(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-44" />
        <Skeleton className="h-40 w-full rounded-xl" />
        <Skeleton className="h-60 w-full rounded-xl" />
      </div>
    );
  }

  if (error || !faculty) {
    return (
      <div className="space-y-4">
        <Link
          href="/faculty"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Faculty Directory
        </Link>
        <Alert variant="destructive">{error || "Faculty record not found."}</Alert>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Link
        href="/faculty"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Faculty Directory
      </Link>

      <Card>
        <CardContent className="flex flex-col gap-5 p-6 sm:flex-row sm:items-center">
          <Avatar name={faculty.full_name} className="h-20 w-20 text-lg" />
          <div className="flex-1 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-bold">{faculty.full_name}</h1>
              <Badge variant={getStatusBadgeTone(faculty.account_status)}>
                {faculty.account_status}
              </Badge>
            </div>
            <div className="grid gap-x-6 gap-y-1.5 text-sm sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <span className="text-muted-foreground">Faculty Code: </span>
                <span className="font-mono font-medium">{faculty.faculty_code}</span>
              </div>
              <div>
                <span className="text-muted-foreground">Email: </span>
                <span>{faculty.email}</span>
              </div>
              <div>
                <span className="text-muted-foreground">Phone: </span>
                <span>{faculty.phone || "—"}</span>
              </div>
              <div>
                <span className="text-muted-foreground">Department: </span>
                <span>{faculty.department_name || faculty.department_code}</span>
              </div>
              <div>
                <span className="text-muted-foreground">Designation: </span>
                <span>{faculty.designation}</span>
              </div>
              <div>
                <span className="text-muted-foreground">Qualification: </span>
                <span>{faculty.qualification || "—"}</span>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <BookOpen className="h-4 w-4 text-primary" />
              Assigned Course Offerings
            </CardTitle>
            <CardDescription>
              Course offerings scoped to this faculty member for marks entry and student roster access.
            </CardDescription>
          </div>
          {canUpdate && (
            <Button size="sm" onClick={() => setAssignOpen(true)}>
              <Plus className="h-4 w-4" />
              Assign Course Offering
            </Button>
          )}
        </CardHeader>
        <CardContent>
          {assignments.length === 0 ? (
            <p className="py-6 text-center text-sm text-muted-foreground">
              No course offerings assigned yet.
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Course</TableHead>
                  <TableHead>Program / Dept</TableHead>
                  <TableHead>Academic Year & Semester</TableHead>
                  <TableHead>Batch / Section</TableHead>
                  <TableHead>Credits</TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {assignments.map((a) => (
                  <TableRow key={a.course_offering_id}>
                    <TableCell className="font-medium">
                      {a.course_code} — {a.course_title}
                    </TableCell>
                    <TableCell className="text-xs">
                      {a.program_code} ({a.department_code})
                    </TableCell>
                    <TableCell className="text-xs">
                      {a.academic_year_name} · {a.semester_name}
                    </TableCell>
                    <TableCell className="text-xs">
                      {a.batch_name}
                      {a.section_name ? ` · Sec ${a.section_name}` : ""}
                    </TableCell>
                    <TableCell className="tabular-nums text-xs">
                      {a.credits ?? "—"}
                    </TableCell>
                    <TableCell>
                      <Badge variant={a.is_active ? "success" : "secondary"}>
                        {a.is_active ? "ACTIVE" : "INACTIVE"}
                      </Badge>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Dialog open={assignOpen} onOpenChange={setAssignOpen}>
        <DialogContent onClose={() => setAssignOpen(false)}>
          <DialogHeader>
            <DialogTitle>Assign Course Offering</DialogTitle>
            <DialogDescription>
              Select an active course offering in {faculty.department_code} to assign to{" "}
              {faculty.full_name}.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleAssignOffering} className="mt-4 space-y-4">
            <div className="space-y-1.5">
              <Label>Course Offering</Label>
              <Select
                value={selectedOfferingId}
                onChange={(e) => setSelectedOfferingId(e.target.value)}
              >
                {offerings.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.course_code} — {o.course_title} ({o.semester_name}, Batch{" "}
                    {o.batch_name})
                  </option>
                ))}
              </Select>
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setAssignOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={assigning}>
                Assign Offering
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

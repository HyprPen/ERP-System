"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  CheckCircle2,
  Edit2,
  Layers,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
  UserCheck,
  Users,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { formatDateTime, formatDecimal, getStatusBadgeTone } from "@/lib/formatters";
import type { CourseOffering, FacultyMember, PageMeta, Student } from "@/lib/types";
import {
  createExamComponent,
  createExamRegistration,
  deleteExamComponent,
  evaluateExamEligibility,
  getExam,
  getExamEligibility,
  listExamComponents,
  listExamRegistrations,
  replaceExamComponents,
  syncExamRegistrations,
  updateExamComponent,
  updateExamRegistration,
  type ExamComponentPayload,
} from "@/lib/m7/api";
import type {
  ComponentType,
  ExamComponentItem,
  ExamEligibilitySummary,
  ExamItem,
  ExamRegistrationItem,
  RegistrationStatus,
} from "@/lib/m7/types";
import { useToast } from "@/hooks/use-toast";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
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
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const COMPONENT_TYPES: ComponentType[] = [
  "INTERNAL_ASSESSMENT",
  "MID_SEMESTER",
  "END_SEMESTER",
  "PRACTICAL",
  "LABORATORY",
  "VIVA",
  "PROJECT",
];

const REGISTRATION_STATUSES: RegistrationStatus[] = [
  "REGISTERED",
  "DEBARRED",
  "ABSENT",
  "MALPRACTICE",
  "WITHHELD",
];

interface DraftBatchComponent {
  key: string;
  component_type: ComponentType;
  name: string;
  max_marks: string;
  passing_marks: string;
  weight_percentage: string;
  is_mandatory_to_pass: boolean;
  assigned_faculty_id: string;
  display_order: number;
}

export function ExamDetailManager({ examId }: { examId: string }) {
  const { hasPermission } = useAuth();
  const { toast } = useToast();
  const canManage = hasPermission("exams.manage");

  const [tab, setTab] = useState("components");
  const [exam, setExam] = useState<ExamItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Refs
  const [offerings, setOfferings] = useState<CourseOffering[]>([]);
  const [facultyList, setFacultyList] = useState<FacultyMember[]>([]);
  const [students, setStudents] = useState<Student[]>([]);

  // Component Builder state
  const [selectedOfferingId, setSelectedOfferingId] = useState("");
  const [components, setComponents] = useState<ExamComponentItem[]>([]);
  const [compLoading, setCompLoading] = useState(false);

  // Single Component modal
  const [compModalOpen, setCompModalOpen] = useState(false);
  const [editingComp, setEditingComp] = useState<ExamComponentItem | null>(null);
  const [compType, setCompType] = useState<ComponentType>("END_SEMESTER");
  const [compName, setCompName] = useState("");
  const [compMaxMarks, setCompMaxMarks] = useState("100");
  const [compPassingMarks, setCompPassingMarks] = useState("40");
  const [compWeightPct, setCompWeightPct] = useState("0");
  const [compMandatory, setCompMandatory] = useState(true);
  const [compFacultyId, setCompFacultyId] = useState("");
  const [compOrder, setCompOrder] = useState("1");
  const [compSaving, setCompSaving] = useState(false);
  const [compFormError, setCompFormError] = useState<string | null>(null);

  // Batch Weighted Builder modal
  const [batchModalOpen, setBatchModalOpen] = useState(false);
  const [batchRows, setBatchRows] = useState<DraftBatchComponent[]>([]);
  const [batchSaving, setBatchSaving] = useState(false);
  const [batchError, setBatchError] = useState<string | null>(null);

  // Registrations & Eligibility state
  const [registrations, setRegistrations] = useState<ExamRegistrationItem[]>([]);
  const [regMeta, setRegMeta] = useState<PageMeta | null>(null);
  const [regLoading, setRegLoading] = useState(false);
  const [regOfferingFilter, setRegOfferingFilter] = useState("");
  const [regStatusFilter, setRegStatusFilter] = useState("");
  const [regEligibleFilter, setRegEligibleFilter] = useState("");
  const [regPage, setRegPage] = useState(1);
  const [syncing, setSyncing] = useState(false);
  const [eligibilitySummary, setEligibilitySummary] =
    useState<ExamEligibilitySummary | null>(null);

  // Manual registration modal
  const [addRegOpen, setAddRegOpen] = useState(false);
  const [regStudentId, setRegStudentId] = useState("");
  const [regOfferingId, setRegOfferingId] = useState("");
  const [regHallTicket, setRegHallTicket] = useState("");
  const [regStatus, setRegStatus] = useState<RegistrationStatus>("REGISTERED");
  const [regEligible, setRegEligible] = useState(true);
  const [regReason, setRegReason] = useState("");
  const [regSaving, setRegSaving] = useState(false);
  const [regFormError, setRegFormError] = useState<string | null>(null);

  // Edit registration modal
  const [editRegOpen, setEditRegOpen] = useState(false);
  const [editingReg, setEditingReg] = useState<ExamRegistrationItem | null>(null);

  // Eligibility bulk threshold modal
  const [eligOpen, setEligOpen] = useState(false);
  const [eligMinPct, setEligMinPct] = useState("75");
  const [attendanceMap, setAttendanceMap] = useState<Record<string, string>>({});
  const [eligSaving, setEligSaving] = useState(false);

  const loadExamAndRefs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [examRes, offRes, facRes, stuRes] = await Promise.allSettled([
        getExam(examId),
        apiFetch<CourseOffering[]>("/academic/course-offerings", { params: { page_size: 200 } }),
        apiFetch<FacultyMember[]>("/faculty", { params: { page_size: 200 } }),
        apiFetch<Student[]>("/students", { params: { page_size: 200 } }),
      ]);
      if (examRes.status === "rejected") {
        throw examRes.reason;
      }
      const ex = examRes.value.data;
      setExam(ex);
      setEligMinPct(String(ex.eligibility_min_attendance_pct ?? "75"));

      const allOfferings =
        offRes.status === "fulfilled" ? offRes.value.data || [] : [];
      setOfferings(allOfferings);
      if (facRes.status === "fulfilled") setFacultyList(facRes.value.data || []);
      if (stuRes.status === "fulfilled") setStudents(stuRes.value.data || []);

      if (!selectedOfferingId) {
        if (ex.course_offering_id) {
          setSelectedOfferingId(ex.course_offering_id);
        } else {
          const matching = allOfferings.filter(
            (o) =>
              o.academic_year_id === ex.academic_year_id &&
              o.semester_id === ex.semester_id &&
              (!ex.department_id || o.department_id === ex.department_id)
          );
          const first = matching[0] || allOfferings[0];
          if (first) setSelectedOfferingId(first.id);
        }
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load examination.");
    } finally {
      setLoading(false);
    }
  }, [examId, selectedOfferingId]);

  useEffect(() => {
    void loadExamAndRefs();
  }, [loadExamAndRefs]);

  const relevantOfferings = useMemo(() => {
    if (!exam) return offerings;
    const filtered = offerings.filter(
      (o) =>
        o.academic_year_id === exam.academic_year_id &&
        o.semester_id === exam.semester_id &&
        (!exam.department_id || o.department_id === exam.department_id) &&
        (!exam.program_id || o.program_id === exam.program_id)
    );
    return filtered.length > 0 ? filtered : offerings;
  }, [exam, offerings]);

  const loadComponents = useCallback(async () => {
    if (!examId) return;
    setCompLoading(true);
    try {
      const res = await listExamComponents(
        examId,
        selectedOfferingId || undefined
      );
      setComponents(res.data || []);
    } catch (err) {
      toast({
        title: "Failed to load components",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setCompLoading(false);
    }
  }, [examId, selectedOfferingId, toast]);

  useEffect(() => {
    void loadComponents();
  }, [loadComponents]);

  const loadRegistrations = useCallback(async () => {
    if (!examId) return;
    setRegLoading(true);
    try {
      const [regRes, eligRes] = await Promise.allSettled([
        listExamRegistrations(examId, {
          course_offering_id: regOfferingFilter || undefined,
          registration_status: regStatusFilter || undefined,
          is_eligible:
            regEligibleFilter === ""
              ? undefined
              : regEligibleFilter === "true",
          page: regPage,
          page_size: 20,
        }),
        getExamEligibility(examId, regOfferingFilter || undefined),
      ]);
      if (regRes.status === "fulfilled") {
        setRegistrations(regRes.value.data || []);
        setRegMeta(regRes.value.meta || null);
      }
      if (eligRes.status === "fulfilled") {
        setEligibilitySummary(eligRes.value.data);
      }
    } finally {
      setRegLoading(false);
    }
  }, [examId, regOfferingFilter, regStatusFilter, regEligibleFilter, regPage]);

  useEffect(() => {
    if (tab === "registrations") {
      void loadRegistrations();
    }
  }, [tab, loadRegistrations]);

  const totalWeight = useMemo(() => {
    return components.reduce(
      (sum, c) => sum + Number(c.weight_percentage || 0),
      0
    );
  }, [components]);

  const weightStatus = useMemo(() => {
    const rounded = Math.round(totalWeight * 100) / 100;
    if (components.length === 0) {
      return { tone: "outline" as const, label: "No components configured" };
    }
    if (Math.abs(rounded - 100) < 0.01) {
      return { tone: "success" as const, label: "100.00% Weighted Mode" };
    }
    if (Math.abs(rounded) < 0.01) {
      return { tone: "secondary" as const, label: "0.00% Raw Marks Mode" };
    }
    return {
      tone: "warning" as const,
      label: `${rounded.toFixed(2)}% (Must equal 100% or 0%)`,
    };
  }, [components.length, totalWeight]);

  const openAddComponent = () => {
    setEditingComp(null);
    setCompFormError(null);
    setCompType("END_SEMESTER");
    setCompName("");
    setCompMaxMarks("100");
    setCompPassingMarks("40");
    setCompWeightPct("0");
    setCompMandatory(true);
    setCompFacultyId("");
    setCompOrder(String(components.length + 1));
    setCompModalOpen(true);
  };

  const openEditComponent = (comp: ExamComponentItem) => {
    setEditingComp(comp);
    setCompFormError(null);
    setCompType(comp.component_type);
    setCompName(comp.name);
    setCompMaxMarks(String(comp.max_marks));
    setCompPassingMarks(String(comp.passing_marks));
    setCompWeightPct(String(comp.weight_percentage));
    setCompMandatory(comp.is_mandatory_to_pass);
    setCompFacultyId(comp.assigned_faculty_id || "");
    setCompOrder(String(comp.display_order));
    setCompModalOpen(true);
  };

  const handleSaveComponent = async (e: React.FormEvent) => {
    e.preventDefault();
    setCompFormError(null);
    if (!selectedOfferingId) {
      setCompFormError("Please select a course offering first.");
      return;
    }
    const maxM = Number(compMaxMarks);
    const passM = Number(compPassingMarks);
    const weight = Number(compWeightPct);
    const order = Number(compOrder) || 1;
    if (!compName.trim() || Number.isNaN(maxM) || maxM <= 0) {
      setCompFormError("Valid component name and positive max marks are required.");
      return;
    }
    if (Number.isNaN(passM) || passM < 0 || passM > maxM) {
      setCompFormError("Passing marks must be between 0 and max marks.");
      return;
    }
    if (Number.isNaN(weight) || weight < 0 || weight > 100) {
      setCompFormError("Weight percentage must be between 0 and 100.");
      return;
    }

    setCompSaving(true);
    try {
      if (editingComp) {
        await updateExamComponent(examId, editingComp.id, {
          component_type: compType,
          name: compName.trim(),
          max_marks: maxM,
          passing_marks: passM,
          weight_percentage: weight,
          is_mandatory_to_pass: compMandatory,
          assigned_faculty_id: compFacultyId || null,
          display_order: order,
        });
        toast({ title: "Component updated", variant: "success" });
      } else {
        await createExamComponent(examId, {
          course_offering_id: selectedOfferingId,
          component_type: compType,
          name: compName.trim(),
          max_marks: maxM,
          passing_marks: passM,
          weight_percentage: weight,
          is_mandatory_to_pass: compMandatory,
          assigned_faculty_id: compFacultyId || null,
          display_order: order,
        });
        toast({ title: "Component added", variant: "success" });
      }
      setCompModalOpen(false);
      await loadComponents();
    } catch (err) {
      setCompFormError(
        err instanceof ApiError
          ? `${err.message} (Tip: Use "Weighted Batch Builder" to add multiple weighted components totaling 100% atomically.)`
          : "Failed to save component."
      );
    } finally {
      setCompSaving(false);
    }
  };

  const handleDeleteComponent = async (comp: ExamComponentItem) => {
    try {
      await deleteExamComponent(examId, comp.id);
      toast({ title: `Deleted ${comp.name}`, variant: "success" });
      await loadComponents();
    } catch (err) {
      toast({
        title: "Cannot delete component",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    }
  };

  const openBatchBuilder = () => {
    setBatchError(null);
    if (components.length > 0) {
      setBatchRows(
        components.map((c, idx) => ({
          key: c.id,
          component_type: c.component_type,
          name: c.name,
          max_marks: String(c.max_marks),
          passing_marks: String(c.passing_marks),
          weight_percentage: String(c.weight_percentage),
          is_mandatory_to_pass: c.is_mandatory_to_pass,
          assigned_faculty_id: c.assigned_faculty_id || "",
          display_order: c.display_order || idx + 1,
        }))
      );
    } else {
      setBatchRows([
        {
          key: `row-1-${Date.now()}`,
          component_type: "INTERNAL_ASSESSMENT",
          name: "Internal Assessment",
          max_marks: "30",
          passing_marks: "12",
          weight_percentage: "30",
          is_mandatory_to_pass: true,
          assigned_faculty_id: "",
          display_order: 1,
        },
        {
          key: `row-2-${Date.now()}`,
          component_type: "END_SEMESTER",
          name: "End Semester Theory",
          max_marks: "70",
          passing_marks: "28",
          weight_percentage: "70",
          is_mandatory_to_pass: true,
          assigned_faculty_id: "",
          display_order: 2,
        },
      ]);
    }
    setBatchModalOpen(true);
  };

  const batchTotalWeight = useMemo(() => {
    return batchRows.reduce((s, r) => s + Number(r.weight_percentage || 0), 0);
  }, [batchRows]);

  const handleSaveBatch = async (e: React.FormEvent) => {
    e.preventDefault();
    setBatchError(null);
    if (!selectedOfferingId) {
      setBatchError("Select a course offering first.");
      return;
    }
    if (batchRows.length === 0) {
      setBatchError("Add at least one component.");
      return;
    }
    const rounded = Math.round(batchTotalWeight * 100) / 100;
    if (Math.abs(rounded - 100) >= 0.01 && Math.abs(rounded) >= 0.01) {
      setBatchError(
        `Total weight must equal 100.00% (weighted) or 0.00% (raw). Current total: ${rounded.toFixed(2)}%`
      );
      return;
    }

    const payload: ExamComponentPayload[] = batchRows.map((r, idx) => ({
      course_offering_id: selectedOfferingId,
      component_type: r.component_type,
      name: r.name.trim(),
      max_marks: Number(r.max_marks),
      passing_marks: Number(r.passing_marks),
      weight_percentage: Number(r.weight_percentage),
      is_mandatory_to_pass: r.is_mandatory_to_pass,
      assigned_faculty_id: r.assigned_faculty_id || null,
      display_order: idx + 1,
    }));

    setBatchSaving(true);
    try {
      await replaceExamComponents(examId, selectedOfferingId, payload);
      toast({ title: "Offering components saved", variant: "success" });
      setBatchModalOpen(false);
      await loadComponents();
    } catch (err) {
      setBatchError(
        err instanceof ApiError ? err.message : "Failed to save batch components."
      );
    } finally {
      setBatchSaving(false);
    }
  };

  const handleSyncRegistrations = async () => {
    setSyncing(true);
    try {
      const res = await syncExamRegistrations(
        examId,
        regOfferingFilter || undefined
      );
      toast({
        title: "Registrations synced",
        description: `Created ${res.data.created_count} new registration(s) from enrollments.`,
        variant: "success",
      });
      await loadRegistrations();
    } catch (err) {
      toast({
        title: "Sync failed",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setSyncing(false);
    }
  };

  const openAddRegModal = () => {
    setRegFormError(null);
    setRegStudentId(students[0]?.id || "");
    setRegOfferingId(regOfferingFilter || relevantOfferings[0]?.id || "");
    setRegHallTicket("");
    setRegStatus("REGISTERED");
    setRegEligible(true);
    setRegReason("");
    setAddRegOpen(true);
  };

  const handleCreateReg = async (e: React.FormEvent) => {
    e.preventDefault();
    setRegFormError(null);
    if (!regStudentId || !regOfferingId) {
      setRegFormError("Student and Course Offering are required.");
      return;
    }
    setRegSaving(true);
    try {
      await createExamRegistration(examId, {
        student_id: regStudentId,
        course_offering_id: regOfferingId,
        hall_ticket_number: regHallTicket.trim() || null,
        is_eligible: regEligible,
        ineligibility_reason: regReason.trim() || null,
        registration_status: regStatus,
      });
      toast({ title: "Student registered for exam", variant: "success" });
      setAddRegOpen(false);
      await loadRegistrations();
    } catch (err) {
      setRegFormError(err instanceof ApiError ? err.message : "Failed to register student.");
    } finally {
      setRegSaving(false);
    }
  };

  const openEditRegModal = (reg: ExamRegistrationItem) => {
    setEditingReg(reg);
    setRegFormError(null);
    setRegHallTicket(reg.hall_ticket_number || "");
    setRegStatus(reg.registration_status);
    setRegEligible(reg.is_eligible);
    setRegReason(reg.ineligibility_reason || "");
    setEditRegOpen(true);
  };

  const handleUpdateReg = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingReg) return;
    setRegFormError(null);
    setRegSaving(true);
    try {
      await updateExamRegistration(examId, editingReg.id, {
        hall_ticket_number: regHallTicket.trim() || null,
        is_eligible: regEligible,
        ineligibility_reason: regReason.trim() || null,
        registration_status: regStatus,
      });
      toast({ title: "Registration updated", variant: "success" });
      setEditRegOpen(false);
      await loadRegistrations();
    } catch (err) {
      setRegFormError(err instanceof ApiError ? err.message : "Failed to update registration.");
    } finally {
      setRegSaving(false);
    }
  };

  const openEligibilityModal = () => {
    const initial: Record<string, string> = {};
    for (const r of registrations) {
      initial[r.id] = r.is_eligible ? "85" : "60";
    }
    setAttendanceMap(initial);
    setEligOpen(true);
  };

  const handleEvaluateEligibility = async (e: React.FormEvent) => {
    e.preventDefault();
    const minPct = Number(eligMinPct || 0);
    if (Number.isNaN(minPct) || minPct < 0 || minPct > 100) {
      toast({
        title: "Invalid threshold",
        description: "Minimum attendance must be between 0 and 100.",
        variant: "destructive",
      });
      return;
    }
    setEligSaving(true);
    try {
      const records = registrations.map((r) => ({
        registration_id: r.id,
        attendance_pct: Number(attendanceMap[r.id] ?? 100),
      }));
      await evaluateExamEligibility(examId, {
        course_offering_id: regOfferingFilter || null,
        min_attendance_pct: minPct,
        records,
      });
      toast({ title: "Eligibility evaluated", variant: "success" });
      setEligOpen(false);
      await loadRegistrations();
    } catch (err) {
      toast({
        title: "Eligibility evaluation failed",
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setEligSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-80 w-full" />
      </div>
    );
  }

  if (error || !exam) {
    return (
      <div className="space-y-4">
        <Link
          href="/exams"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Examinations
        </Link>
        <Alert variant="destructive" title="Examination not available">
          {error || "Examination record was not found."}
        </Alert>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <Link
            href="/exams"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            All Examinations
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              {exam.name}
            </h1>
            <Badge variant={getStatusBadgeTone(exam.status)}>{exam.status}</Badge>
            <Badge variant="outline">{exam.exam_type}</Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            <span className="font-mono">{exam.exam_code}</span> ·{" "}
            {exam.academic_year_name || "Session"} · {exam.semester_name || "Semester"}
            {exam.department_name ? ` · ${exam.department_name}` : " · Institution-wide"}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Link
            href={`/marks?examId=${exam.id}`}
            className="inline-flex h-9 items-center gap-1.5 rounded-md border border-input bg-background px-3 text-sm font-medium text-foreground hover:bg-accent"
          >
            Go to Marks Entry
          </Link>
          <Button variant="outline" size="sm" onClick={() => void loadExamAndRefs()}>
            <RefreshCw className="h-4 w-4" />
            Refresh
          </Button>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Academic Session</CardDescription>
            <CardTitle className="text-lg">
              {exam.academic_year_name || "—"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            {exam.semester_name || "—"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Min Attendance Threshold</CardDescription>
            <CardTitle className="text-lg">
              {formatDecimal(exam.eligibility_min_attendance_pct, 1)}%
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Used for eligibility evaluation
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Marks Entry Deadline</CardDescription>
            <CardTitle className="text-base">
              {exam.marks_entry_deadline
                ? formatDateTime(exam.marks_entry_deadline)
                : "Not set"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Faculty submission cutoff
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Total Registrations</CardDescription>
            <CardTitle className="text-lg">
              {exam.registration_count ?? registrations.length}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Synced student-course registrations
          </CardContent>
        </Card>
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="components">
            <Layers className="mr-1.5 h-4 w-4" />
            Component Builder
          </TabsTrigger>
          <TabsTrigger value="registrations">
            <Users className="mr-1.5 h-4 w-4" />
            Registrations & Eligibility
          </TabsTrigger>
        </TabsList>

        <TabsContent value="components">
          <Card>
            <CardHeader className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="space-y-1">
                <CardTitle>Assessment Components & Weightage</CardTitle>
                <CardDescription>
                  Configure max marks, passing marks, weights, mandatory pass flags, and assigned faculty per course offering.
                </CardDescription>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={weightStatus.tone}>{weightStatus.label}</Badge>
                {canManage && (
                  <>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={!selectedOfferingId}
                      onClick={openBatchBuilder}
                    >
                      <Layers className="h-4 w-4" />
                      Batch Weight Builder
                    </Button>
                    <Button
                      size="sm"
                      disabled={!selectedOfferingId}
                      onClick={openAddComponent}
                    >
                      <Plus className="h-4 w-4" />
                      Add Component
                    </Button>
                  </>
                )}
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="max-w-md space-y-1.5">
                <Label htmlFor="comp-offering-select">Course Offering</Label>
                <Select
                  id="comp-offering-select"
                  value={selectedOfferingId}
                  onChange={(e) => setSelectedOfferingId(e.target.value)}
                >
                  <option value="">All Course Offerings</option>
                  {relevantOfferings.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.course_code} — {o.course_title} ({o.batch_name}
                      {o.section_name ? `-${o.section_name}` : ""})
                    </option>
                  ))}
                </Select>
              </div>

              {compLoading ? (
                <div className="space-y-2">
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-10 w-full" />
                </div>
              ) : components.length === 0 ? (
                <div className="rounded-lg border border-dashed border-border p-8 text-center">
                  <p className="text-sm font-medium text-foreground">
                    No exam components configured for this offering
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Use &ldquo;Batch Weight Builder&rdquo; for weighted components (summing to 100%) or &ldquo;Add Component&rdquo; for raw-marks mode (0%).
                  </p>
                </div>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Order</TableHead>
                      <TableHead>Component</TableHead>
                      <TableHead>Type</TableHead>
                      <TableHead>Course</TableHead>
                      <TableHead>Max / Pass</TableHead>
                      <TableHead>Weight %</TableHead>
                      <TableHead>Mandatory</TableHead>
                      <TableHead>Assigned Faculty</TableHead>
                      {canManage && <TableHead className="text-right">Actions</TableHead>}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {components.map((c) => (
                      <TableRow key={c.id}>
                        <TableCell className="font-mono text-xs">
                          #{c.display_order}
                        </TableCell>
                        <TableCell className="font-medium text-foreground">
                          {c.name}
                        </TableCell>
                        <TableCell>
                          <Badge variant="outline">
                            {c.component_type.replace(/_/g, " ")}
                          </Badge>
                        </TableCell>
                        <TableCell className="text-xs text-muted-foreground">
                          {c.course_code || "—"}
                        </TableCell>
                        <TableCell className="text-sm">
                          {formatDecimal(c.max_marks, 1)} /{" "}
                          <span className="text-muted-foreground">
                            {formatDecimal(c.passing_marks, 1)}
                          </span>
                        </TableCell>
                        <TableCell className="font-medium">
                          {formatDecimal(c.weight_percentage, 2)}%
                        </TableCell>
                        <TableCell>
                          <Badge variant={c.is_mandatory_to_pass ? "default" : "secondary"}>
                            {c.is_mandatory_to_pass ? "Mandatory" : "Optional"}
                          </Badge>
                        </TableCell>
                        <TableCell className="text-xs text-muted-foreground">
                          {c.assigned_faculty_name || "Offering Default"}
                        </TableCell>
                        {canManage && (
                          <TableCell className="text-right">
                            <div className="inline-flex items-center gap-1">
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => openEditComponent(c)}
                                aria-label={`Edit ${c.name}`}
                              >
                                <Edit2 className="h-3.5 w-3.5" />
                              </Button>
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => void handleDeleteComponent(c)}
                                aria-label={`Delete ${c.name}`}
                              >
                                <Trash2 className="h-3.5 w-3.5 text-rose-500" />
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
        </TabsContent>

        <TabsContent value="registrations">
          <Card>
            <CardHeader className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle>Exam Registrations & Eligibility</CardTitle>
                <CardDescription>
                  Sync enrolled students into this examination, evaluate attendance eligibility, or update debarred/withheld statuses.
                </CardDescription>
              </div>
              {canManage && (
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={openEligibilityModal}
                    disabled={registrations.length === 0}
                  >
                    <ShieldCheck className="h-4 w-4" />
                    Evaluate Eligibility
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={openAddRegModal}
                  >
                    <Plus className="h-4 w-4" />
                    Add Registration
                  </Button>
                  <Button
                    size="sm"
                    loading={syncing}
                    onClick={() => void handleSyncRegistrations()}
                  >
                    <UserCheck className="h-4 w-4" />
                    Sync from Enrollments
                  </Button>
                </div>
              )}
            </CardHeader>
            <CardContent className="space-y-4">
              {eligibilitySummary && (
                <div className="grid gap-3 sm:grid-cols-3">
                  <div className="rounded-lg border border-border bg-muted/30 p-3">
                    <p className="text-xs text-muted-foreground">Total Registered</p>
                    <p className="text-lg font-semibold">
                      {eligibilitySummary.total_registrations}
                    </p>
                  </div>
                  <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3">
                    <p className="text-xs text-emerald-700 dark:text-emerald-300">
                      Eligible Students
                    </p>
                    <p className="text-lg font-semibold text-emerald-700 dark:text-emerald-300">
                      {eligibilitySummary.eligible_count}
                    </p>
                  </div>
                  <div className="rounded-lg border border-rose-500/30 bg-rose-500/5 p-3">
                    <p className="text-xs text-rose-700 dark:text-rose-300">
                      Ineligible / Debarred
                    </p>
                    <p className="text-lg font-semibold text-rose-700 dark:text-rose-300">
                      {eligibilitySummary.ineligible_count}
                    </p>
                  </div>
                </div>
              )}

              <div className="grid gap-3 sm:grid-cols-3">
                <Select
                  aria-label="Filter registrations by offering"
                  value={regOfferingFilter}
                  onChange={(e) => {
                    setRegOfferingFilter(e.target.value);
                    setRegPage(1);
                  }}
                >
                  <option value="">All Course Offerings</option>
                  {relevantOfferings.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.course_code} — {o.course_title}
                    </option>
                  ))}
                </Select>
                <Select
                  aria-label="Filter by registration status"
                  value={regStatusFilter}
                  onChange={(e) => {
                    setRegStatusFilter(e.target.value);
                    setRegPage(1);
                  }}
                >
                  <option value="">All Registration Statuses</option>
                  {REGISTRATION_STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </Select>
                <Select
                  aria-label="Filter by eligibility"
                  value={regEligibleFilter}
                  onChange={(e) => {
                    setRegEligibleFilter(e.target.value);
                    setRegPage(1);
                  }}
                >
                  <option value="">All Eligibility</option>
                  <option value="true">Eligible Only</option>
                  <option value="false">Ineligible Only</option>
                </Select>
              </div>

              {regLoading ? (
                <div className="space-y-2">
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-10 w-full" />
                </div>
              ) : registrations.length === 0 ? (
                <div className="rounded-lg border border-dashed border-border p-8 text-center">
                  <p className="text-sm font-medium text-foreground">
                    No exam registrations yet
                  </p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Click &ldquo;Sync from Enrollments&rdquo; to automatically register enrolled students.
                  </p>
                </div>
              ) : (
                <>
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Student</TableHead>
                        <TableHead>Course</TableHead>
                        <TableHead>Hall Ticket</TableHead>
                        <TableHead>Eligibility</TableHead>
                        <TableHead>Status</TableHead>
                        <TableHead>Reason</TableHead>
                        {canManage && <TableHead className="text-right">Action</TableHead>}
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {registrations.map((reg) => (
                        <TableRow key={reg.id}>
                          <TableCell>
                            <div className="font-medium text-foreground">
                              {reg.student_name || "Student"}
                            </div>
                            <div className="text-xs font-mono text-muted-foreground">
                              {reg.roll_number} ({reg.student_uid})
                            </div>
                          </TableCell>
                          <TableCell className="text-xs">
                            <span className="font-medium">{reg.course_code}</span>{" "}
                            <span className="text-muted-foreground">
                              {reg.course_title}
                            </span>
                          </TableCell>
                          <TableCell className="font-mono text-xs">
                            {reg.hall_ticket_number || "—"}
                          </TableCell>
                          <TableCell>
                            <Badge variant={reg.is_eligible ? "success" : "destructive"}>
                              {reg.is_eligible ? "Eligible" : "Ineligible"}
                            </Badge>
                          </TableCell>
                          <TableCell>
                            <Badge variant={getStatusBadgeTone(reg.registration_status)}>
                              {reg.registration_status}
                            </Badge>
                          </TableCell>
                          <TableCell className="max-w-xs truncate text-xs text-muted-foreground">
                            {reg.ineligibility_reason || "—"}
                          </TableCell>
                          {canManage && (
                            <TableCell className="text-right">
                              <Button
                                variant="ghost"
                                size="sm"
                                onClick={() => openEditRegModal(reg)}
                              >
                                <Edit2 className="h-3.5 w-3.5" />
                                Edit
                              </Button>
                            </TableCell>
                          )}
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>

                  {regMeta && regMeta.total_pages > 1 && (
                    <div className="flex items-center justify-between border-t border-border pt-3 text-xs text-muted-foreground">
                      <span>
                        Page {regMeta.page} of {regMeta.total_pages} ({regMeta.total} records)
                      </span>
                      <div className="flex items-center gap-2">
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={regMeta.page <= 1}
                          onClick={() => setRegPage((p) => Math.max(1, p - 1))}
                        >
                          Previous
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={regMeta.page >= regMeta.total_pages}
                          onClick={() => setRegPage((p) => p + 1)}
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
        </TabsContent>
      </Tabs>

      {/* Single Component Modal */}
      <Dialog open={compModalOpen} onOpenChange={setCompModalOpen}>
        <DialogContent onClose={() => setCompModalOpen(false)}>
          <DialogHeader>
            <DialogTitle>
              {editingComp ? "Edit Exam Component" : "Add Exam Component"}
            </DialogTitle>
            <DialogDescription>
              Note: Component weights for an offering must sum to 100% (weighted) or 0% (raw).
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSaveComponent} className="mt-4 space-y-4">
            {compFormError && <Alert variant="destructive">{compFormError}</Alert>}
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label>Component Type *</Label>
                <Select
                  value={compType}
                  onChange={(e) => setCompType(e.target.value as ComponentType)}
                >
                  {COMPONENT_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t.replace(/_/g, " ")}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label>Display Name *</Label>
                <Input
                  value={compName}
                  onChange={(e) => setCompName(e.target.value)}
                  placeholder="End Semester Theory"
                  required
                />
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="space-y-1.5">
                <Label>Max Marks *</Label>
                <Input
                  type="number"
                  step="0.5"
                  min={1}
                  value={compMaxMarks}
                  onChange={(e) => setCompMaxMarks(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1.5">
                <Label>Passing Marks *</Label>
                <Input
                  type="number"
                  step="0.5"
                  min={0}
                  value={compPassingMarks}
                  onChange={(e) => setCompPassingMarks(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1.5">
                <Label>Weight %</Label>
                <Input
                  type="number"
                  step="0.5"
                  min={0}
                  max={100}
                  value={compWeightPct}
                  onChange={(e) => setCompWeightPct(e.target.value)}
                />
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label>Assigned Faculty</Label>
                <Select
                  value={compFacultyId}
                  onChange={(e) => setCompFacultyId(e.target.value)}
                >
                  <option value="">Offering Default Faculty</option>
                  {facultyList.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.full_name} ({f.faculty_code})
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label>Display Order</Label>
                <Input
                  type="number"
                  min={1}
                  value={compOrder}
                  onChange={(e) => setCompOrder(e.target.value)}
                />
              </div>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-border p-3">
              <div>
                <p className="text-sm font-medium">Mandatory to Pass</p>
                <p className="text-xs text-muted-foreground">
                  Student fails subject if this component is below passing marks.
                </p>
              </div>
              <Switch checked={compMandatory} onCheckedChange={setCompMandatory} />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setCompModalOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={compSaving}>
                {editingComp ? "Save Component" : "Add Component"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Batch Weighted Builder Modal */}
      <Dialog open={batchModalOpen} onOpenChange={setBatchModalOpen}>
        <DialogContent className="max-w-4xl" onClose={() => setBatchModalOpen(false)}>
          <DialogHeader>
            <DialogTitle>Batch Offering Component Builder</DialogTitle>
            <DialogDescription>
              Configure all components for this offering together so weights sum atomically to 100.00% (weighted) or 0.00% (raw).
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleSaveBatch} className="mt-4 space-y-4">
            {batchError && <Alert variant="destructive">{batchError}</Alert>}
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-muted/40 px-3 py-2">
              <div className="flex items-center gap-2 text-sm">
                <CheckCircle2 className="h-4 w-4 text-primary" />
                <span>
                  Current Weight Sum:{" "}
                  <strong>{batchTotalWeight.toFixed(2)}%</strong>
                </span>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() =>
                  setBatchRows((prev) => [
                    ...prev,
                    {
                      key: `row-${Date.now()}`,
                      component_type: "PRACTICAL",
                      name: "Practical",
                      max_marks: "50",
                      passing_marks: "20",
                      weight_percentage: "0",
                      is_mandatory_to_pass: true,
                      assigned_faculty_id: "",
                      display_order: prev.length + 1,
                    },
                  ])
                }
              >
                <Plus className="h-3.5 w-3.5" />
                Add Row
              </Button>
            </div>

            <div className="space-y-3">
              {batchRows.map((row, idx) => (
                <div
                  key={row.key}
                  className="grid gap-2 rounded-lg border border-border p-3 md:grid-cols-12"
                >
                  <div className="md:col-span-3">
                    <Label className="text-xs">Type</Label>
                    <Select
                      value={row.component_type}
                      onChange={(e) => {
                        const val = e.target.value as ComponentType;
                        setBatchRows((prev) =>
                          prev.map((r, i) =>
                            i === idx ? { ...r, component_type: val } : r
                          )
                        );
                      }}
                    >
                      {COMPONENT_TYPES.map((t) => (
                        <option key={t} value={t}>
                          {t}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div className="md:col-span-3">
                    <Label className="text-xs">Name</Label>
                    <Input
                      value={row.name}
                      onChange={(e) =>
                        setBatchRows((prev) =>
                          prev.map((r, i) =>
                            i === idx ? { ...r, name: e.target.value } : r
                          )
                        )
                      }
                      required
                    />
                  </div>
                  <div className="md:col-span-1">
                    <Label className="text-xs">Max</Label>
                    <Input
                      type="number"
                      min={1}
                      value={row.max_marks}
                      onChange={(e) =>
                        setBatchRows((prev) =>
                          prev.map((r, i) =>
                            i === idx ? { ...r, max_marks: e.target.value } : r
                          )
                        )
                      }
                      required
                    />
                  </div>
                  <div className="md:col-span-1">
                    <Label className="text-xs">Pass</Label>
                    <Input
                      type="number"
                      min={0}
                      value={row.passing_marks}
                      onChange={(e) =>
                        setBatchRows((prev) =>
                          prev.map((r, i) =>
                            i === idx
                              ? { ...r, passing_marks: e.target.value }
                              : r
                          )
                        )
                      }
                      required
                    />
                  </div>
                  <div className="md:col-span-2">
                    <Label className="text-xs">Weight %</Label>
                    <Input
                      type="number"
                      min={0}
                      max={100}
                      step="0.5"
                      value={row.weight_percentage}
                      onChange={(e) =>
                        setBatchRows((prev) =>
                          prev.map((r, i) =>
                            i === idx
                              ? { ...r, weight_percentage: e.target.value }
                              : r
                          )
                        )
                      }
                      required
                    />
                  </div>
                  <div className="flex items-end justify-between gap-2 md:col-span-2">
                    <label className="flex items-center gap-1.5 text-xs">
                      <input
                        type="checkbox"
                        checked={row.is_mandatory_to_pass}
                        onChange={(e) =>
                          setBatchRows((prev) =>
                            prev.map((r, i) =>
                              i === idx
                                ? { ...r, is_mandatory_to_pass: e.target.checked }
                                : r
                            )
                          )
                        }
                      />
                      Mandatory
                    </label>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      disabled={batchRows.length <= 1}
                      onClick={() =>
                        setBatchRows((prev) => prev.filter((_, i) => i !== idx))
                      }
                    >
                      <Trash2 className="h-3.5 w-3.5 text-rose-500" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setBatchModalOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={batchSaving}>
                Replace & Save Offering Components
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Manual Registration Modal */}
      <Dialog open={addRegOpen} onOpenChange={setAddRegOpen}>
        <DialogContent onClose={() => setAddRegOpen(false)}>
          <DialogHeader>
            <DialogTitle>Add Exam Registration</DialogTitle>
            <DialogDescription>
              Register an individual student for a course offering in this exam.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleCreateReg} className="mt-4 space-y-4">
            {regFormError && <Alert variant="destructive">{regFormError}</Alert>}
            <div className="space-y-1.5">
              <Label>Student *</Label>
              <Select
                value={regStudentId}
                onChange={(e) => setRegStudentId(e.target.value)}
                required
              >
                <option value="">Select Student</option>
                {students.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.roll_number} — {s.full_name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label>Course Offering *</Label>
              <Select
                value={regOfferingId}
                onChange={(e) => setRegOfferingId(e.target.value)}
                required
              >
                <option value="">Select Course Offering</option>
                {relevantOfferings.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.course_code} — {o.course_title}
                  </option>
                ))}
              </Select>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label>Hall Ticket Number</Label>
                <Input
                  value={regHallTicket}
                  onChange={(e) => setRegHallTicket(e.target.value)}
                  placeholder="Auto-generated if blank"
                />
              </div>
              <div className="space-y-1.5">
                <Label>Status</Label>
                <Select
                  value={regStatus}
                  onChange={(e) =>
                    setRegStatus(e.target.value as RegistrationStatus)
                  }
                >
                  {REGISTRATION_STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </Select>
              </div>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-border p-3">
              <span className="text-sm font-medium">Eligible for Exam</span>
              <Switch checked={regEligible} onCheckedChange={setRegEligible} />
            </div>
            {!regEligible && (
              <div className="space-y-1.5">
                <Label>Ineligibility Reason</Label>
                <Input
                  value={regReason}
                  onChange={(e) => setRegReason(e.target.value)}
                  placeholder="Attendance shortage / administrative hold"
                />
              </div>
            )}
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setAddRegOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={regSaving}>
                Create Registration
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Edit Registration Modal */}
      <Dialog open={editRegOpen} onOpenChange={setEditRegOpen}>
        <DialogContent onClose={() => setEditRegOpen(false)}>
          <DialogHeader>
            <DialogTitle>Update Registration & Eligibility</DialogTitle>
            <DialogDescription>
              {editingReg?.student_name} ({editingReg?.roll_number}) —{" "}
              {editingReg?.course_code}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleUpdateReg} className="mt-4 space-y-4">
            {regFormError && <Alert variant="destructive">{regFormError}</Alert>}
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label>Hall Ticket Number</Label>
                <Input
                  value={regHallTicket}
                  onChange={(e) => setRegHallTicket(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label>Registration Status</Label>
                <Select
                  value={regStatus}
                  onChange={(e) =>
                    setRegStatus(e.target.value as RegistrationStatus)
                  }
                >
                  {REGISTRATION_STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </Select>
              </div>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-border p-3">
              <span className="text-sm font-medium">Eligible</span>
              <Switch checked={regEligible} onCheckedChange={setRegEligible} />
            </div>
            <div className="space-y-1.5">
              <Label>Remarks / Ineligibility Reason</Label>
              <Input
                value={regReason}
                onChange={(e) => setRegReason(e.target.value)}
                placeholder="Optional reason for debarment / hold"
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setEditRegOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={regSaving}>
                Save Changes
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Attendance Eligibility Modal */}
      <Dialog open={eligOpen} onOpenChange={setEligOpen}>
        <DialogContent className="max-w-2xl" onClose={() => setEligOpen(false)}>
          <DialogHeader>
            <DialogTitle>Evaluate Attendance Eligibility</DialogTitle>
            <DialogDescription>
              Enter student attendance percentages against the minimum threshold to automatically mark ELIGIBLE or DEBARRED.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleEvaluateEligibility} className="mt-4 space-y-4">
            <div className="max-w-xs space-y-1.5">
              <Label>Minimum Attendance % Threshold</Label>
              <Input
                type="number"
                min={0}
                max={100}
                step="0.5"
                value={eligMinPct}
                onChange={(e) => setEligMinPct(e.target.value)}
                required
              />
            </div>
            <div className="max-h-72 overflow-y-auto rounded-lg border border-border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Student</TableHead>
                    <TableHead>Course</TableHead>
                    <TableHead className="w-36">Attendance %</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {registrations.map((r) => (
                    <TableRow key={r.id}>
                      <TableCell className="text-xs">
                        <span className="font-medium">{r.student_name}</span> (
                        {r.roll_number})
                      </TableCell>
                      <TableCell className="text-xs">{r.course_code}</TableCell>
                      <TableCell>
                        <Input
                          type="number"
                          min={0}
                          max={100}
                          step="0.5"
                          value={attendanceMap[r.id] ?? "85"}
                          onChange={(e) =>
                            setAttendanceMap((prev) => ({
                              ...prev,
                              [r.id]: e.target.value,
                            }))
                          }
                        />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setEligOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={eligSaving}>
                Apply Eligibility Rules
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

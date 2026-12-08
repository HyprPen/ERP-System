"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { FileSpreadsheet, History, PenTool } from "lucide-react";
import { apiFetch } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type { CourseOffering } from "@/lib/types";
import { listExamComponents, listExams } from "@/lib/m7/api";
import type { ExamComponentItem, ExamItem } from "@/lib/m7/types";
import { Alert } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { BulkMarksImport } from "./bulk-marks-import";
import { ManualMarksGrid } from "./manual-marks-grid";
import { MarksHistoryTab } from "./marks-history-tab";

export function MarksManager() {
  const { user, hasAnyPermission } = useAuth();
  const searchParams = useSearchParams();
  const initialExamId = searchParams.get("examId") || "";

  const canAccess = hasAnyPermission(
    "marks.read",
    "marks.enter",
    "marks.import",
    "marks.submit",
    "marks.verify",
    "marks.lock"
  );

  const [tab, setTab] = useState("grid");
  const [exams, setExams] = useState<ExamItem[]>([]);
  const [offerings, setOfferings] = useState<CourseOffering[]>([]);
  const [components, setComponents] = useState<ExamComponentItem[]>([]);
  const [loadingRefs, setLoadingRefs] = useState(true);

  const [examId, setExamId] = useState(initialExamId);
  const [offeringId, setOfferingId] = useState("");
  const [componentId, setComponentId] = useState("");

  const loadInitialRefs = useCallback(async () => {
    setLoadingRefs(true);
    try {
      const [exRes, offRes] = await Promise.allSettled([
        listExams({ page_size: 100 }),
        apiFetch<CourseOffering[]>("/academic/course-offerings", {
          params: { page_size: 200 },
        }),
      ]);
      const loadedExams =
        exRes.status === "fulfilled" ? exRes.value.data || [] : [];
      const loadedOffs =
        offRes.status === "fulfilled" ? offRes.value.data || [] : [];
      setExams(loadedExams);
      setOfferings(loadedOffs);

      if (!examId && loadedExams.length > 0) {
        setExamId(loadedExams[0].id);
      }
    } finally {
      setLoadingRefs(false);
    }
  }, [examId]);

  useEffect(() => {
    if (canAccess) {
      void loadInitialRefs();
    } else {
      setLoadingRefs(false);
    }
  }, [canAccess, loadInitialRefs]);

  const selectedExam = useMemo(
    () => exams.find((e) => e.id === examId) || null,
    [exams, examId]
  );

  const scopedOfferings = useMemo(() => {
    if (!selectedExam) return offerings;
    let filtered = offerings.filter(
      (o) =>
        o.academic_year_id === selectedExam.academic_year_id &&
        o.semester_id === selectedExam.semester_id &&
        (!selectedExam.department_id ||
          o.department_id === selectedExam.department_id) &&
        (!selectedExam.program_id || o.program_id === selectedExam.program_id)
    );
    if (selectedExam.course_offering_id) {
      filtered = filtered.filter((o) => o.id === selectedExam.course_offering_id);
    }
    if (
      user?.faculty_id &&
      user.roles.includes("Faculty") &&
      !user.roles.some((r) =>
        [
          "Super Administrator",
          "College Administrator",
          "Examination Controller",
          "Department HOD",
          "Auditor",
        ].includes(r)
      )
    ) {
      const facMatched = filtered.filter((o) => o.faculty_id === user.faculty_id);
      if (facMatched.length > 0) filtered = facMatched;
    }
    return filtered.length > 0 ? filtered : offerings;
  }, [selectedExam, offerings, user]);

  useEffect(() => {
    if (scopedOfferings.length > 0) {
      const stillValid = scopedOfferings.some((o) => o.id === offeringId);
      if (!stillValid) {
        setOfferingId(scopedOfferings[0].id);
        setComponentId("");
      }
    } else {
      setOfferingId("");
      setComponentId("");
    }
  }, [scopedOfferings, offeringId]);

  useEffect(() => {
    if (!examId || !offeringId) {
      setComponents([]);
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const res = await listExamComponents(examId, offeringId);
        if (!cancelled) {
          setComponents(res.data || []);
        }
      } catch {
        if (!cancelled) setComponents([]);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [examId, offeringId]);

  if (!canAccess) {
    return (
      <Alert variant="destructive" title="Access Denied">
        Marks management is restricted to authorized academic and examination staff.
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          Marks Management
        </h1>
        <p className="text-sm text-muted-foreground">
          Enter manual component marks, run 2-step validated CSV/Excel bulk imports, verify/lock marks, and inspect full change history.
        </p>
      </div>

      <Card>
        <CardContent className="pt-5">
          {loadingRefs ? (
            <div className="grid gap-4 md:grid-cols-3">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : (
            <div className="grid gap-4 md:grid-cols-3">
              <div className="space-y-1.5">
                <Label htmlFor="marks-exam-select">Examination</Label>
                <Select
                  id="marks-exam-select"
                  value={examId}
                  onChange={(e) => {
                    setExamId(e.target.value);
                    setComponentId("");
                  }}
                >
                  <option value="">Select Examination</option>
                  {exams.map((ex) => (
                    <option key={ex.id} value={ex.id}>
                      {ex.exam_code} — {ex.name}
                    </option>
                  ))}
                </Select>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="marks-offering-select">Course Offering</Label>
                <Select
                  id="marks-offering-select"
                  value={offeringId}
                  onChange={(e) => {
                    setOfferingId(e.target.value);
                    setComponentId("");
                  }}
                >
                  <option value="">Select Course Offering</option>
                  {scopedOfferings.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.course_code} — {o.course_title} ({o.batch_name}
                      {o.section_name ? `-${o.section_name}` : ""})
                    </option>
                  ))}
                </Select>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="marks-component-select">
                  Exam Component (Optional)
                </Label>
                <Select
                  id="marks-component-select"
                  value={componentId}
                  onChange={(e) => setComponentId(e.target.value)}
                >
                  <option value="">All Components</option>
                  {components.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} ({c.component_type}, Max {c.max_marks})
                    </option>
                  ))}
                </Select>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="grid">
            <PenTool className="mr-1.5 h-4 w-4" />
            Manual Marks Grid
          </TabsTrigger>
          <TabsTrigger value="import">
            <FileSpreadsheet className="mr-1.5 h-4 w-4" />
            Bulk CSV / Excel Import
          </TabsTrigger>
          <TabsTrigger value="history">
            <History className="mr-1.5 h-4 w-4" />
            Marks Change History
          </TabsTrigger>
        </TabsList>

        <TabsContent value="grid">
          <ManualMarksGrid
            examId={examId}
            offeringId={offeringId}
            componentId={componentId || undefined}
          />
        </TabsContent>

        <TabsContent value="import">
          <BulkMarksImport
            examId={examId}
            offeringId={offeringId}
            componentId={componentId || undefined}
          />
        </TabsContent>

        <TabsContent value="history">
          <MarksHistoryTab
            examId={examId || undefined}
            offeringId={offeringId || undefined}
            componentId={componentId || undefined}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}

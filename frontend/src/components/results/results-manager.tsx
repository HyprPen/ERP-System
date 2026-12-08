"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Calculator,
  ChevronDown,
  ChevronUp,
  Scale,
  SlidersHorizontal,
  UserCheck,
  X,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { formatDecimal, getStatusBadgeTone } from "@/lib/formatters";
import { getStudentResults } from "@/lib/m7/api";
import type { ResultItem } from "@/lib/m7/types";
import type { Student } from "@/lib/types";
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
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { GradeSchemesTab } from "./grade-schemes-tab";
import { ResultLifecycleTab } from "./result-lifecycle-tab";
import { RevaluationQueueTab } from "./revaluation-queue-tab";
import { StudentResultsView } from "./student-results-view";

function ResultsManagerInner() {
  const { user, hasAnyPermission } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const studentIdParam = searchParams.get("student_id")?.trim() || "";

  const [tab, setTab] = useState("lifecycle");
  const [studentProfile, setStudentProfile] = useState<Student | null>(null);
  const [studentResults, setStudentResults] = useState<ResultItem[]>([]);
  const [studentLoading, setStudentLoading] = useState(false);
  const [studentError, setStudentError] = useState<string | null>(null);
  const [expandedResultId, setExpandedResultId] = useState<string | null>(null);

  const isStaff = user?.roles.some((r) =>
    [
      "Super Administrator",
      "College Administrator",
      "Examination Controller",
      "Department HOD",
      "Faculty",
      "Auditor",
    ].includes(r)
  );
  const isStudentOrGuardian =
    !isStaff &&
    user?.roles.some((r) => r === "Student" || r === "Guardian");

  const canAccess = hasAnyPermission(
    "results.read",
    "results.preview",
    "results.calculate",
    "results.verify",
    "results.approve",
    "results.publish"
  );

  const loadStudentScopedResults = useCallback(async () => {
    if (!studentIdParam || isStudentOrGuardian || !canAccess) {
      setStudentProfile(null);
      setStudentResults([]);
      setStudentError(null);
      return;
    }
    setStudentLoading(true);
    setStudentError(null);
    try {
      const [resOut, stuOut] = await Promise.allSettled([
        getStudentResults(studentIdParam),
        apiFetch<Student>(`/students/${studentIdParam}`),
      ]);
      if (stuOut.status === "fulfilled") {
        setStudentProfile(stuOut.value.data);
      } else {
        setStudentProfile(null);
      }
      if (resOut.status === "rejected") {
        throw resOut.reason;
      }
      const rows = resOut.value.data || [];
      setStudentResults(rows);
      setExpandedResultId(rows[0]?.id ?? null);
    } catch (err) {
      setStudentResults([]);
      setStudentError(
        err instanceof ApiError
          ? err.message
          : "Failed to load results for the selected student."
      );
    } finally {
      setStudentLoading(false);
    }
  }, [studentIdParam, isStudentOrGuardian, canAccess]);

  useEffect(() => {
    void loadStudentScopedResults();
  }, [loadStudentScopedResults]);

  if (isStudentOrGuardian) {
    return <StudentResultsView />;
  }

  if (!canAccess) {
    return (
      <Alert variant="destructive" title="Access Denied">
        You do not have permission to view examination results.
      </Alert>
    );
  }

  const displayStudentName =
    studentProfile?.full_name ||
    studentResults[0]?.student_name ||
    "Selected Student";
  const displayRoll =
    studentProfile?.roll_number || studentResults[0]?.roll_number;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-foreground">
          Results, Grading & Revaluations
        </h1>
        <p className="text-sm text-muted-foreground">
          Manage configurable grading schemes, simulate & calculate SGPA/CGPA results, control publication lifecycles, and process revaluations.
        </p>
      </div>

      {studentIdParam && (
        <Card className="border-primary/40">
          <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <UserCheck className="h-4 w-4 text-primary" />
                Academic Results — {displayStudentName}
                {displayRoll ? (
                  <span className="font-mono text-xs font-normal text-muted-foreground">
                    ({displayRoll})
                  </span>
                ) : null}
              </CardTitle>
              <CardDescription>
                Showing examination results filtered for this student record.
              </CardDescription>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => router.push("/results")}
            >
              <X className="h-3.5 w-3.5" />
              Clear Student Filter
            </Button>
          </CardHeader>
          <CardContent className="space-y-4">
            {studentError && <Alert variant="destructive">{studentError}</Alert>}
            {studentLoading ? (
              <div className="space-y-2">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : studentResults.length === 0 && !studentError ? (
              <div className="rounded-lg border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
                No calculated or published results found for this student yet.
              </div>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Exam</TableHead>
                    <TableHead>Session / Sem</TableHead>
                    <TableHead>Marks</TableHead>
                    <TableHead>%</TableHead>
                    <TableHead>SGPA / CGPA</TableHead>
                    <TableHead>Credits</TableHead>
                    <TableHead>Result</TableHead>
                    <TableHead>Lifecycle</TableHead>
                    <TableHead className="text-right">Subjects</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {studentResults.map((res) => {
                    const isExpanded = expandedResultId === res.id;
                    return (
                      <React.Fragment key={res.id}>
                        <TableRow>
                          <TableCell className="text-xs">
                            <div className="font-medium">
                              {res.exam_name || res.exam_code}
                            </div>
                            <div className="font-mono text-muted-foreground">
                              {res.exam_code}
                            </div>
                          </TableCell>
                          <TableCell className="text-xs">
                            <div>{res.academic_year_name || "—"}</div>
                            <div className="text-muted-foreground">
                              {res.semester_name || "—"}
                            </div>
                          </TableCell>
                          <TableCell className="font-mono text-xs">
                            {formatDecimal(res.total_marks_obtained, 1)} /{" "}
                            {formatDecimal(res.max_total_marks, 1)}
                          </TableCell>
                          <TableCell>{formatDecimal(res.percentage)}%</TableCell>
                          <TableCell>
                            <span className="font-semibold">
                              {formatDecimal(res.sgpa)}
                            </span>{" "}
                            <span className="text-xs text-muted-foreground">
                              / {formatDecimal(res.cgpa)}
                            </span>
                          </TableCell>
                          <TableCell className="text-xs">
                            {formatDecimal(res.credits_earned, 1)} /{" "}
                            {formatDecimal(res.credits_attempted, 1)}
                          </TableCell>
                          <TableCell>
                            <Badge variant={getStatusBadgeTone(res.result_status)}>
                              {res.result_status}
                            </Badge>
                          </TableCell>
                          <TableCell>
                            <Badge variant={getStatusBadgeTone(res.lifecycle_status)}>
                              {res.lifecycle_status}
                            </Badge>
                          </TableCell>
                          <TableCell className="text-right">
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() =>
                                setExpandedResultId(isExpanded ? null : res.id)
                              }
                            >
                              {isExpanded ? (
                                <>
                                  <ChevronUp className="h-3.5 w-3.5" />
                                  Hide
                                </>
                              ) : (
                                <>
                                  <ChevronDown className="h-3.5 w-3.5" />
                                  Breakdown
                                </>
                              )}
                            </Button>
                          </TableCell>
                        </TableRow>
                        {isExpanded && res.subjects && res.subjects.length > 0 && (
                          <TableRow>
                            <TableCell colSpan={9} className="bg-muted/20 p-3">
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
                                  {res.subjects.map((sub) => (
                                    <TableRow key={sub.id}>
                                      <TableCell className="text-xs">
                                        <span className="font-medium">
                                          {sub.course_code}
                                        </span>{" "}
                                        — {sub.course_title}
                                      </TableCell>
                                      <TableCell className="font-mono text-xs">
                                        {formatDecimal(sub.raw_marks_obtained, 1)} /{" "}
                                        {formatDecimal(sub.raw_max_marks, 1)}
                                      </TableCell>
                                      <TableCell className="text-xs">
                                        {formatDecimal(sub.weighted_percentage)}%
                                      </TableCell>
                                      <TableCell className="text-xs">
                                        {sub.grade_letter} ({formatDecimal(sub.grade_point)})
                                      </TableCell>
                                      <TableCell className="text-xs">
                                        {formatDecimal(sub.credits_earned, 1)} /{" "}
                                        {formatDecimal(sub.credits, 1)}
                                      </TableCell>
                                      <TableCell>
                                        <Badge
                                          variant={getStatusBadgeTone(sub.subject_status)}
                                        >
                                          {sub.subject_status}
                                        </Badge>
                                      </TableCell>
                                    </TableRow>
                                  ))}
                                </TableBody>
                              </Table>
                            </TableCell>
                          </TableRow>
                        )}
                      </React.Fragment>
                    );
                  })}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      )}

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="lifecycle">
            <Calculator className="mr-1.5 h-4 w-4" />
            Calculation & Lifecycle
          </TabsTrigger>
          <TabsTrigger value="schemes">
            <SlidersHorizontal className="mr-1.5 h-4 w-4" />
            Grading Schemes & Bands
          </TabsTrigger>
          <TabsTrigger value="revaluations">
            <Scale className="mr-1.5 h-4 w-4" />
            Revaluation Queue
          </TabsTrigger>
        </TabsList>

        <TabsContent value="lifecycle">
          <ResultLifecycleTab />
        </TabsContent>

        <TabsContent value="schemes">
          <GradeSchemesTab />
        </TabsContent>

        <TabsContent value="revaluations">
          <RevaluationQueueTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}

export function ResultsManager() {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full" />}>
      <ResultsManagerInner />
    </Suspense>
  );
}

"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  Lock,
  RefreshCw,
  Save,
  Send,
  ShieldAlert,
  Wrench,
} from "lucide-react";
import { ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { formatDecimal, getStatusBadgeTone } from "@/lib/formatters";
import {
  correctMark,
  getMarksGrid,
  saveMarksGrid,
  transitionMarksWorkflow,
} from "@/lib/m7/api";
import type {
  MarkWorkflowStatus,
  MarksGridComponentMeta,
  MarksGridResponse,
  MarksGridRow,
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
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";

interface CellEditState {
  marks_obtained: string;
  is_absent: boolean;
  remarks: string;
  dirty: boolean;
}

function cellKey(regId: string, compId: string): string {
  return `${regId}::${compId}`;
}

export function ManualMarksGrid({
  examId,
  offeringId,
  componentId,
}: {
  examId: string;
  offeringId: string;
  componentId?: string;
}) {
  const { hasPermission } = useAuth();
  const { toast } = useToast();

  const canEnter = hasPermission("marks.enter");
  const canSubmit = hasPermission("marks.submit");
  const canVerify = hasPermission("marks.verify");
  const canLock = hasPermission("marks.lock");
  const canCorrect = hasPermission("marks.correct");

  const [grid, setGrid] = useState<MarksGridResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [edits, setEdits] = useState<Record<string, CellEditState>>({});
  const [saving, setSaving] = useState(false);
  const [transitioning, setTransitioning] = useState<string | null>(null);

  // Controlled Correction dialog
  const [corrOpen, setCorrOpen] = useState(false);
  const [corrTarget, setCorrTarget] = useState<{
    row: MarksGridRow;
    comp: MarksGridComponentMeta;
    markId: string | null;
    currentMarks: string | null;
    currentAbsent: boolean;
    currentRemarks: string | null;
  } | null>(null);
  const [corrMarks, setCorrMarks] = useState("");
  const [corrAbsent, setCorrAbsent] = useState(false);
  const [corrRemarks, setCorrRemarks] = useState("");
  const [corrReason, setCorrReason] = useState("");
  const [corrSaving, setCorrSaving] = useState(false);
  const [corrError, setCorrError] = useState<string | null>(null);

  const loadGrid = useCallback(async () => {
    if (!examId || !offeringId) {
      setGrid(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await getMarksGrid({
        exam_id: examId,
        course_offering_id: offeringId,
        exam_component_id: componentId || undefined,
      });
      setGrid(res.data);
      const nextEdits: Record<string, CellEditState> = {};
      for (const row of res.data.rows) {
        for (const comp of res.data.components) {
          const cell = row.components[comp.id];
          nextEdits[cellKey(row.exam_registration_id, comp.id)] = {
            marks_obtained: cell?.marks_obtained ?? "",
            is_absent: Boolean(cell?.is_absent),
            remarks: cell?.remarks ?? "",
            dirty: false,
          };
        }
      }
      setEdits(nextEdits);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load marks grid.");
      setGrid(null);
    } finally {
      setLoading(false);
    }
  }, [examId, offeringId, componentId]);

  useEffect(() => {
    void loadGrid();
  }, [loadGrid]);

  const validationErrors = useMemo(() => {
    const errs: Record<string, string> = {};
    if (!grid) return errs;
    for (const row of grid.rows) {
      for (const comp of grid.components) {
        const key = cellKey(row.exam_registration_id, comp.id);
        const state = edits[key];
        if (!state || state.is_absent) continue;
        if (state.marks_obtained.trim() === "") continue;
        const val = Number(state.marks_obtained);
        const maxM = Number(comp.max_marks);
        if (Number.isNaN(val)) {
          errs[key] = "Invalid number";
        } else if (val < 0 || val > maxM) {
          errs[key] = `Must be 0–${maxM}`;
        }
      }
    }
    return errs;
  }, [grid, edits]);

  const statusCounts = useMemo(() => {
    const counts: Record<MarkWorkflowStatus, number> = {
      DRAFT: 0,
      SUBMITTED: 0,
      VERIFIED: 0,
      LOCKED: 0,
    };
    if (!grid) return counts;
    for (const row of grid.rows) {
      for (const comp of grid.components) {
        const st = row.components[comp.id]?.workflow_status || "DRAFT";
        if (st in counts) counts[st]++;
      }
    }
    return counts;
  }, [grid]);

  const handleSaveDraft = async () => {
    if (!grid) return;
    if (Object.keys(validationErrors).length > 0) {
      toast({
        title: "Fix validation errors",
        description: "One or more marks exceed component max marks or are invalid.",
        variant: "destructive",
      });
      return;
    }

    const entries: Array<{
      exam_registration_id: string;
      exam_component_id: string;
      marks_obtained: number | null;
      is_absent: boolean;
      remarks?: string | null;
    }> = [];

    for (const row of grid.rows) {
      for (const comp of grid.components) {
        const cell = row.components[comp.id];
        if (cell && cell.workflow_status !== "DRAFT") continue;
        const key = cellKey(row.exam_registration_id, comp.id);
        const st = edits[key];
        if (!st) continue;
        if (!st.dirty && !cell?.mark_id && !st.is_absent && st.marks_obtained.trim() === "") {
          continue;
        }
        if (st.dirty || cell?.mark_id) {
          if (st.is_absent) {
            entries.push({
              exam_registration_id: row.exam_registration_id,
              exam_component_id: comp.id,
              marks_obtained: null,
              is_absent: true,
              remarks: st.remarks.trim() || null,
            });
          } else if (st.marks_obtained.trim() !== "") {
            entries.push({
              exam_registration_id: row.exam_registration_id,
              exam_component_id: comp.id,
              marks_obtained: Number(st.marks_obtained),
              is_absent: false,
              remarks: st.remarks.trim() || null,
            });
          }
        }
      }
    }

    if (entries.length === 0) {
      toast({
        title: "No draft marks to save",
        description: "Enter marks or mark absent for at least one student.",
        variant: "warning",
      });
      return;
    }

    setSaving(true);
    try {
      const res = await saveMarksGrid({
        exam_id: examId,
        course_offering_id: offeringId,
        entries,
      });
      toast({
        title: "Draft marks saved",
        description: `Saved ${res.data.saved_count} mark record(s).`,
        variant: "success",
      });
      await loadGrid();
    } catch (err) {
      toast({
        title: "Save failed",
        description: err instanceof ApiError ? err.message : "Could not save draft marks.",
        variant: "destructive",
      });
    } finally {
      setSaving(false);
    }
  };

  const handleWorkflowTransition = async (action: "submit" | "verify" | "lock") => {
    setTransitioning(action);
    try {
      const res = await transitionMarksWorkflow(action, {
        exam_id: examId,
        course_offering_id: offeringId,
        exam_component_id: componentId || undefined,
      });
      toast({
        title: `Marks ${action}ed`,
        description: `Transitioned ${res.data.transitioned_count} record(s) to ${res.data.workflow_status}.`,
        variant: "success",
      });
      await loadGrid();
    } catch (err) {
      toast({
        title: `Cannot ${action} marks`,
        description: err instanceof ApiError ? err.message : undefined,
        variant: "destructive",
      });
    } finally {
      setTransitioning(null);
    }
  };

  const openCorrectionDialog = (
    row: MarksGridRow,
    comp: MarksGridComponentMeta
  ) => {
    const cell = row.components[comp.id];
    setCorrTarget({
      row,
      comp,
      markId: cell?.mark_id || null,
      currentMarks: cell?.marks_obtained ?? null,
      currentAbsent: Boolean(cell?.is_absent),
      currentRemarks: cell?.remarks ?? null,
    });
    setCorrMarks(cell?.marks_obtained ?? "");
    setCorrAbsent(Boolean(cell?.is_absent));
    setCorrRemarks(cell?.remarks ?? "");
    setCorrReason("");
    setCorrError(null);
    setCorrOpen(true);
  };

  const handleSaveCorrection = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!corrTarget) return;
    setCorrError(null);
    if (corrReason.trim().length < 10) {
      setCorrError("Correction reason must be at least 10 characters.");
      return;
    }
    const maxM = Number(corrTarget.comp.max_marks);
    if (!corrAbsent) {
      if (corrMarks.trim() === "") {
        setCorrError("Provide marks or mark the student absent.");
        return;
      }
      const val = Number(corrMarks);
      if (Number.isNaN(val) || val < 0 || val > maxM) {
        setCorrError(`Marks must be between 0 and ${maxM}.`);
        return;
      }
    }

    setCorrSaving(true);
    try {
      await correctMark({
        mark_id: corrTarget.markId || undefined,
        exam_registration_id: corrTarget.row.exam_registration_id,
        exam_component_id: corrTarget.comp.id,
        marks_obtained: corrAbsent ? null : Number(corrMarks),
        is_absent: corrAbsent,
        remarks: corrRemarks.trim() || null,
        reason: corrReason.trim(),
      });
      toast({ title: "Controlled correction applied", variant: "success" });
      setCorrOpen(false);
      await loadGrid();
    } catch (err) {
      setCorrError(
        err instanceof ApiError ? err.message : "Failed to apply correction."
      );
    } finally {
      setCorrSaving(false);
    }
  };

  if (!examId || !offeringId) {
    return (
      <Alert variant="info" title="Select Examination & Course Offering">
        Choose an examination and course offering above to load the marks entry grid.
      </Alert>
    );
  }

  return (
    <Card>
      <CardHeader className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <CardTitle>
            Manual Marks Grid{" "}
            {grid?.course_code ? `— ${grid.course_code}: ${grid.course_title}` : ""}
          </CardTitle>
          <CardDescription>
            Enter component marks or mark absent, save drafts, and progress through Faculty Submit → HOD Verify → Controller Lock.
          </CardDescription>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => void loadGrid()}>
            <RefreshCw className="h-4 w-4" />
            Reload
          </Button>
          {canEnter && (
            <Button
              size="sm"
              variant="secondary"
              loading={saving}
              onClick={() => void handleSaveDraft()}
              disabled={!grid || grid.rows.length === 0 || grid.components.length === 0}
            >
              <Save className="h-4 w-4" />
              Save Draft
            </Button>
          )}
          {canSubmit && (
            <Button
              size="sm"
              loading={transitioning === "submit"}
              onClick={() => void handleWorkflowTransition("submit")}
              disabled={statusCounts.DRAFT === 0}
            >
              <Send className="h-4 w-4" />
              Submit Marks
            </Button>
          )}
          {canVerify && (
            <Button
              size="sm"
              variant="outline"
              loading={transitioning === "verify"}
              onClick={() => void handleWorkflowTransition("verify")}
              disabled={statusCounts.SUBMITTED === 0}
            >
              <CheckCircle2 className="h-4 w-4" />
              Verify
            </Button>
          )}
          {canLock && (
            <Button
              size="sm"
              variant="outline"
              loading={transitioning === "lock"}
              onClick={() => void handleWorkflowTransition("lock")}
              disabled={statusCounts.VERIFIED === 0}
            >
              <Lock className="h-4 w-4" />
              Lock
            </Button>
          )}
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {grid && (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Badge variant="warning">Draft: {statusCounts.DRAFT}</Badge>
            <Badge variant="outline">Submitted: {statusCounts.SUBMITTED}</Badge>
            <Badge variant="success">Verified: {statusCounts.VERIFIED}</Badge>
            <Badge variant="default">Locked: {statusCounts.LOCKED}</Badge>
          </div>
        )}

        {error && (
          <Alert variant="destructive" title="Unable to load grid">
            {error}
          </Alert>
        )}

        {loading ? (
          <div className="space-y-2">
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
          </div>
        ) : !grid ? null : grid.components.length === 0 ? (
          <Alert variant="warning" title="No exam components configured">
            Add exam components on the Examinations page before entering marks.
          </Alert>
        ) : grid.rows.length === 0 ? (
          <Alert variant="info" title="No student registrations found">
            Sync registrations on the Examinations detail page for this course offering.
          </Alert>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="min-w-[180px]">Student</TableHead>
                <TableHead>Hall Ticket / Status</TableHead>
                {grid.components.map((c) => (
                  <TableHead key={c.id} className="min-w-[260px]">
                    <div>{c.name}</div>
                    <div className="text-[11px] font-normal normal-case text-muted-foreground">
                      Max: {formatDecimal(c.max_marks, 1)} · Pass:{" "}
                      {formatDecimal(c.passing_marks, 1)} · Wt:{" "}
                      {formatDecimal(c.weight_percentage, 0)}%
                    </div>
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {grid.rows.map((row) => (
                <TableRow key={row.exam_registration_id}>
                  <TableCell>
                    <div className="font-medium text-foreground">
                      {row.student_name}
                    </div>
                    <div className="text-xs font-mono text-muted-foreground">
                      {row.roll_number} · {row.student_uid}
                    </div>
                  </TableCell>
                  <TableCell>
                    <div className="font-mono text-xs text-muted-foreground">
                      {row.hall_ticket_number || "—"}
                    </div>
                    <div className="mt-1 flex items-center gap-1">
                      <Badge variant={getStatusBadgeTone(row.registration_status)}>
                        {row.registration_status}
                      </Badge>
                      {!row.is_eligible && (
                        <Badge variant="destructive">Ineligible</Badge>
                      )}
                    </div>
                  </TableCell>
                  {grid.components.map((comp) => {
                    const cell = row.components[comp.id];
                    const key = cellKey(row.exam_registration_id, comp.id);
                    const state = edits[key] || {
                      marks_obtained: "",
                      is_absent: false,
                      remarks: "",
                      dirty: false,
                    };
                    const wf = cell?.workflow_status || "DRAFT";
                    const editable = canEnter && wf === "DRAFT";
                    const cellErr = validationErrors[key];

                    return (
                      <TableCell key={comp.id}>
                        <div className="space-y-1.5 rounded-lg border border-border/70 bg-muted/20 p-2">
                          <div className="flex items-center justify-between gap-2">
                            <Badge variant={getStatusBadgeTone(wf)}>{wf}</Badge>
                            <div className="flex items-center gap-2">
                              <label className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                                <input
                                  type="checkbox"
                                  checked={state.is_absent}
                                  disabled={!editable}
                                  onChange={(e) => {
                                    const checked = e.target.checked;
                                    setEdits((prev) => ({
                                      ...prev,
                                      [key]: {
                                        ...state,
                                        is_absent: checked,
                                        marks_obtained: checked
                                          ? ""
                                          : state.marks_obtained,
                                        dirty: true,
                                      },
                                    }));
                                  }}
                                />
                                Absent
                              </label>
                              {canCorrect && cell?.mark_id && wf !== "DRAFT" && (
                                <Button
                                  type="button"
                                  variant="ghost"
                                  size="sm"
                                  className="h-6 px-1.5 text-xs"
                                  onClick={() => openCorrectionDialog(row, comp)}
                                >
                                  <Wrench className="h-3 w-3" />
                                  Correct
                                </Button>
                              )}
                            </div>
                          </div>

                          <div className="grid grid-cols-2 gap-1.5">
                            <div>
                              <Input
                                type="number"
                                step="0.5"
                                min={0}
                                max={Number(comp.max_marks)}
                                placeholder={
                                  state.is_absent
                                    ? "AB"
                                    : `0–${comp.max_marks}`
                                }
                                value={state.is_absent ? "" : state.marks_obtained}
                                disabled={!editable || state.is_absent}
                                onChange={(e) =>
                                  setEdits((prev) => ({
                                    ...prev,
                                    [key]: {
                                      ...state,
                                      marks_obtained: e.target.value,
                                      dirty: true,
                                    },
                                  }))
                                }
                                className={
                                  cellErr
                                    ? "h-8 border-rose-500 text-xs"
                                    : "h-8 text-xs"
                                }
                              />
                            </div>
                            <Input
                              placeholder="Remarks"
                              value={state.remarks}
                              disabled={!editable}
                              onChange={(e) =>
                                setEdits((prev) => ({
                                  ...prev,
                                  [key]: {
                                    ...state,
                                    remarks: e.target.value,
                                    dirty: true,
                                  },
                                }))
                              }
                              className="h-8 text-xs"
                            />
                          </div>
                          {cellErr && (
                            <p className="text-[11px] font-medium text-rose-500">
                              {cellErr}
                            </p>
                          )}
                        </div>
                      </TableCell>
                    );
                  })}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>

      <Dialog open={corrOpen} onOpenChange={setCorrOpen}>
        <DialogContent onClose={() => setCorrOpen(false)}>
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <ShieldAlert className="h-5 w-5 text-amber-500" />
              Controlled Marks Correction
            </DialogTitle>
            <DialogDescription>
              {corrTarget?.row.student_name} ({corrTarget?.row.roll_number}) —{" "}
              {corrTarget?.comp.name} (Max: {corrTarget?.comp.max_marks})
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleSaveCorrection} className="mt-4 space-y-4">
            {corrError && <Alert variant="destructive">{corrError}</Alert>}
            <div className="flex items-center gap-2">
              <input
                id="corr-absent"
                type="checkbox"
                checked={corrAbsent}
                onChange={(e) => {
                  setCorrAbsent(e.target.checked);
                  if (e.target.checked) setCorrMarks("");
                }}
              />
              <Label htmlFor="corr-absent">Mark Student Absent</Label>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label>Corrected Marks</Label>
                <Input
                  type="number"
                  step="0.5"
                  min={0}
                  max={Number(corrTarget?.comp.max_marks || 100)}
                  disabled={corrAbsent}
                  value={corrAbsent ? "" : corrMarks}
                  onChange={(e) => setCorrMarks(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label>Remarks</Label>
                <Input
                  value={corrRemarks}
                  onChange={(e) => setCorrRemarks(e.target.value)}
                />
              </div>
            </div>
            <div className="space-y-1.5">
              <Label>Mandatory Audit Reason (min 10 chars) *</Label>
              <Textarea
                rows={3}
                value={corrReason}
                onChange={(e) => setCorrReason(e.target.value)}
                placeholder="Explain why this verified/locked mark is being corrected..."
                required
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setCorrOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={corrSaving}>
                Apply Controlled Correction
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </Card>
  );
}

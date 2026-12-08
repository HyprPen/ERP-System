"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  ClipboardEdit,
  Play,
  RefreshCw,
  Scale,
  XCircle,
} from "lucide-react";
import { ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { formatDateTime, getStatusBadgeTone } from "@/lib/formatters";
import type { PageMeta } from "@/lib/types";
import {
  actionRevaluation,
  applyRevaluation,
  getResultDetail,
  listRevaluations,
} from "@/lib/m7/api";
import type {
  ComponentBreakdownEntry,
  ResultItem,
  RevaluationRequestItem,
  RevaluationStatus,
} from "@/lib/m7/types";
import { useToast } from "@/hooks/use-toast";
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
import { Textarea } from "@/components/ui/textarea";

const STATUSES: RevaluationStatus[] = [
  "PENDING",
  "UNDER_REVIEW",
  "APPROVED",
  "REJECTED",
  "APPLIED",
];

export function RevaluationQueueTab() {
  const { hasPermission } = useAuth();
  const { toast } = useToast();

  const canReview = hasPermission("revaluation.review");
  const canApprove = hasPermission("revaluation.approve");
  const canApply = hasPermission("revaluation.apply");

  const [items, setItems] = useState<RevaluationRequestItem[]>([]);
  const [meta, setMeta] = useState<PageMeta | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);

  // Action modal (review / approve / reject)
  const [actionOpen, setActionOpen] = useState(false);
  const [actionMode, setActionMode] = useState<"review" | "approve" | "reject">(
    "review"
  );
  const [selectedReq, setSelectedReq] = useState<RevaluationRequestItem | null>(
    null
  );
  const [remarks, setRemarks] = useState("");
  const [actionSaving, setActionSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  // Apply modal
  const [applyOpen, setApplyOpen] = useState(false);
  const [applyReq, setApplyReq] = useState<RevaluationRequestItem | null>(null);
  const [applyResultDetail, setApplyResultDetail] = useState<ResultItem | null>(
    null
  );
  const [applySubjectId, setApplySubjectId] = useState("");
  const [applyComponentId, setApplyComponentId] = useState("");
  const [applyMarks, setApplyMarks] = useState("");
  const [applyAbsent, setApplyAbsent] = useState(false);
  const [applyReason, setApplyReason] = useState("");
  const [applySaving, setApplySaving] = useState(false);
  const [applyError, setApplyError] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listRevaluations({
        status: statusFilter || undefined,
        page,
        page_size: 20,
      });
      setItems(res.data || []);
      setMeta(res.meta || null);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Failed to load revaluation requests."
      );
      setItems([]);
    } finally {
      setLoading(false);
    }
  }, [statusFilter, page]);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  const openActionModal = (
    req: RevaluationRequestItem,
    mode: "review" | "approve" | "reject"
  ) => {
    setSelectedReq(req);
    setActionMode(mode);
    setRemarks(req.reviewer_remarks || "");
    setActionError(null);
    setActionOpen(true);
  };

  const handleActionSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedReq) return;
    setActionError(null);
    setActionSaving(true);
    try {
      await actionRevaluation(selectedReq.id, actionMode, {
        reviewer_remarks: remarks.trim() || null,
      });
      toast({
        title: `Revaluation request ${actionMode}ed`,
        variant: "success",
      });
      setActionOpen(false);
      await loadQueue();
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.message : "Failed to update request."
      );
    } finally {
      setActionSaving(false);
    }
  };

  const openApplyModal = async (req: RevaluationRequestItem) => {
    setApplyReq(req);
    setApplyError(null);
    setApplyReason(`Applied revaluation request: ${req.reason}`);
    setApplyMarks("");
    setApplyAbsent(false);
    setApplyOpen(true);

    try {
      const res = await getResultDetail(req.result_id);
      const detail = res.data;
      setApplyResultDetail(detail);
      const defaultSubj =
        detail.subjects?.find((s) => s.id === req.result_subject_id) ||
        detail.subjects?.[0];
      setApplySubjectId(defaultSubj?.id || "");
      const comps = Array.isArray(defaultSubj?.component_breakdown)
        ? (defaultSubj.component_breakdown as ComponentBreakdownEntry[])
        : [];
      setApplyComponentId(comps[0]?.component_id || "");
    } catch (err) {
      setApplyError(
        err instanceof ApiError
          ? err.message
          : "Could not load associated result details."
      );
    }
  };

  const handleApplySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!applyReq) return;
    setApplyError(null);
    if (!applySubjectId) {
      setApplyError("Select a result subject to revise.");
      return;
    }
    if (!applyAbsent && applyMarks.trim() === "") {
      setApplyError("Enter the revised marks or check Absent.");
      return;
    }
    setApplySaving(true);
    try {
      const res = await applyRevaluation(applyReq.id, {
        reason: applyReason.trim() || null,
        mark_updates: [
          {
            result_subject_id: applySubjectId,
            exam_component_id: applyComponentId || null,
            marks_obtained: applyAbsent ? null : Number(applyMarks),
            is_absent: applyAbsent,
            remarks: "Updated via revaluation",
          },
        ],
      });
      toast({
        title: "Revaluation applied",
        description: `Created published result revision #${res.data.revision_no}.`,
        variant: "success",
      });
      setApplyOpen(false);
      await loadQueue();
    } catch (err) {
      setApplyError(
        err instanceof ApiError ? err.message : "Failed to apply revaluation."
      );
    } finally {
      setApplySaving(false);
    }
  };

  const selectedApplySubject = applyResultDetail?.subjects?.find(
    (s) => s.id === applySubjectId
  );
  const applyComponents = Array.isArray(selectedApplySubject?.component_breakdown)
    ? (selectedApplySubject.component_breakdown as ComponentBreakdownEntry[])
    : [];

  return (
    <Card>
      <CardHeader className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2">
            <Scale className="h-5 w-5 text-primary" />
            Revaluation & Correction Queue
          </CardTitle>
          <CardDescription>
            Review student revaluation requests, approve or reject them, and apply approved mark changes as auditable result revisions.
          </CardDescription>
        </div>

        <div className="flex items-center gap-2">
          <Select
            aria-label="Filter revaluation status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="w-44"
          >
            <option value="">All Statuses</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s.replace(/_/g, " ")}
              </option>
            ))}
          </Select>
          <Button variant="outline" size="sm" onClick={() => void loadQueue()}>
            <RefreshCw className="h-4 w-4" />
            Refresh
          </Button>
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
            <Skeleton className="h-12 w-full" />
            <Skeleton className="h-12 w-full" />
          </div>
        ) : items.length === 0 ? (
          <div className="rounded-lg border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
            No revaluation requests found in this queue.
          </div>
        ) : (
          <>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Student</TableHead>
                  <TableHead>Exam / Course</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Reason</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Created</TableHead>
                  <TableHead className="text-right">Workflow Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((req) => (
                  <TableRow key={req.id}>
                    <TableCell>
                      <div className="font-medium text-foreground">
                        {req.student_name || "Student"}
                      </div>
                      <div className="font-mono text-xs text-muted-foreground">
                        {req.roll_number || "—"}
                      </div>
                    </TableCell>
                    <TableCell className="text-xs">
                      <div className="font-medium">{req.exam_code || "—"}</div>
                      <div className="text-muted-foreground">
                        {req.course_code
                          ? `${req.course_code} — ${req.course_title}`
                          : "Overall Result"}
                      </div>
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline">{req.request_type}</Badge>
                    </TableCell>
                    <TableCell className="max-w-xs truncate text-xs">
                      {req.reason}
                    </TableCell>
                    <TableCell>
                      <Badge variant={getStatusBadgeTone(req.status)}>
                        {req.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-xs text-muted-foreground">
                      {formatDateTime(req.created_at)}
                    </TableCell>
                    <TableCell className="text-right">
                      <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                        {canReview &&
                          (req.status === "PENDING" ||
                            req.status === "UNDER_REVIEW") && (
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => openActionModal(req, "review")}
                            >
                              <ClipboardEdit className="h-3.5 w-3.5" />
                              Review
                            </Button>
                          )}
                        {canApprove &&
                          (req.status === "PENDING" ||
                            req.status === "UNDER_REVIEW") && (
                            <>
                              <Button
                                size="sm"
                                onClick={() => openActionModal(req, "approve")}
                              >
                                <CheckCircle2 className="h-3.5 w-3.5" />
                                Approve
                              </Button>
                              <Button
                                variant="destructive"
                                size="sm"
                                onClick={() => openActionModal(req, "reject")}
                              >
                                <XCircle className="h-3.5 w-3.5" />
                                Reject
                              </Button>
                            </>
                          )}
                        {canApply && req.status === "APPROVED" && (
                          <Button
                            size="sm"
                            onClick={() => void openApplyModal(req)}
                          >
                            <Play className="h-3.5 w-3.5" />
                            Apply Revision
                          </Button>
                        )}
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>

            {meta && meta.total_pages > 1 && (
              <div className="mt-4 flex items-center justify-between border-t border-border pt-3 text-xs text-muted-foreground">
                <span>
                  Page {meta.page} of {meta.total_pages} ({meta.total} requests)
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

      {/* Review / Approve / Reject Modal */}
      <Dialog open={actionOpen} onOpenChange={setActionOpen}>
        <DialogContent onClose={() => setActionOpen(false)}>
          <DialogHeader>
            <DialogTitle className="capitalize">
              {actionMode} Revaluation Request
            </DialogTitle>
            <DialogDescription>
              {selectedReq?.student_name} ({selectedReq?.roll_number}) —{" "}
              {selectedReq?.request_type}
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleActionSubmit} className="mt-4 space-y-4">
            {actionError && <Alert variant="destructive">{actionError}</Alert>}
            <div className="rounded-lg border border-border bg-muted/30 p-3 text-xs">
              <p className="font-semibold text-foreground">Student Reason:</p>
              <p className="mt-1 text-muted-foreground">{selectedReq?.reason}</p>
            </div>
            <div className="space-y-1.5">
              <Label>Reviewer Remarks</Label>
              <Textarea
                rows={3}
                value={remarks}
                onChange={(e) => setRemarks(e.target.value)}
                placeholder="Enter review findings or approval/rejection remarks..."
              />
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setActionOpen(false)}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                variant={actionMode === "reject" ? "destructive" : "default"}
                loading={actionSaving}
              >
                Confirm {actionMode}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Apply Revaluation Modal */}
      <Dialog open={applyOpen} onOpenChange={setApplyOpen}>
        <DialogContent onClose={() => setApplyOpen(false)}>
          <DialogHeader>
            <DialogTitle>Apply Approved Revaluation</DialogTitle>
            <DialogDescription>
              Updates the published result deterministically and creates an immutable Result Revision record.
            </DialogDescription>
          </DialogHeader>
          <form onSubmit={handleApplySubmit} className="mt-4 space-y-4">
            {applyError && <Alert variant="destructive">{applyError}</Alert>}
            <div className="space-y-1.5">
              <Label>Target Subject *</Label>
              <Select
                value={applySubjectId}
                onChange={(e) => {
                  const sid = e.target.value;
                  setApplySubjectId(sid);
                  const subj = applyResultDetail?.subjects?.find(
                    (s) => s.id === sid
                  );
                  const comps = Array.isArray(subj?.component_breakdown)
                    ? (subj.component_breakdown as ComponentBreakdownEntry[])
                    : [];
                  setApplyComponentId(comps[0]?.component_id || "");
                }}
                required
              >
                <option value="">Select Subject</option>
                {(applyResultDetail?.subjects || []).map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.course_code} — {s.course_title} (Current:{" "}
                    {s.raw_marks_obtained}/{s.raw_max_marks})
                  </option>
                ))}
              </Select>
            </div>

            {applyComponents.length > 0 && (
              <div className="space-y-1.5">
                <Label>Exam Component</Label>
                <Select
                  value={applyComponentId}
                  onChange={(e) => setApplyComponentId(e.target.value)}
                >
                  {applyComponents.map((c, idx) => (
                    <option key={c.component_id || idx} value={c.component_id || ""}>
                      {c.name || c.component_type} (Current: {c.marks_obtained ?? "AB"}/
                      {c.max_marks})
                    </option>
                  ))}
                </Select>
              </div>
            )}

            <div className="flex items-center gap-2">
              <input
                id="apply-absent"
                type="checkbox"
                checked={applyAbsent}
                onChange={(e) => {
                  setApplyAbsent(e.target.checked);
                  if (e.target.checked) setApplyMarks("");
                }}
              />
              <Label htmlFor="apply-absent">Mark Absent</Label>
            </div>

            <div className="space-y-1.5">
              <Label>Revised Component Marks *</Label>
              <Input
                type="number"
                step="0.5"
                min={0}
                disabled={applyAbsent}
                value={applyAbsent ? "" : applyMarks}
                onChange={(e) => setApplyMarks(e.target.value)}
                placeholder="Enter revised component score"
              />
            </div>

            <div className="space-y-1.5">
              <Label>Audit Revision Reason</Label>
              <Textarea
                rows={2}
                value={applyReason}
                onChange={(e) => setApplyReason(e.target.value)}
              />
            </div>

            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => setApplyOpen(false)}
              >
                Cancel
              </Button>
              <Button type="submit" loading={applySaving}>
                Apply & Create Revision
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </Card>
  );
}

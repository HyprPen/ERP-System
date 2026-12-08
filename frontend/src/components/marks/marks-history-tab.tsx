"use client";

import React, { useCallback, useEffect, useState } from "react";
import { History, RefreshCw } from "lucide-react";
import { ApiError } from "@/lib/api-client";
import { formatDateTime, getStatusBadgeTone } from "@/lib/formatters";
import type { PageMeta } from "@/lib/types";
import { listMarksHistory } from "@/lib/m7/api";
import type { MarksHistoryItem } from "@/lib/m7/types";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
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

const ACTIONS = [
  "CREATE",
  "UPDATE",
  "SUBMIT",
  "VERIFY",
  "LOCK",
  "UNLOCK",
  "CORRECT",
];

export function MarksHistoryTab({
  examId,
  offeringId,
  componentId,
}: {
  examId?: string;
  offeringId?: string;
  componentId?: string;
}) {
  const [rows, setRows] = useState<MarksHistoryItem[]>([]);
  const [meta, setMeta] = useState<PageMeta | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionFilter, setActionFilter] = useState("");
  const [page, setPage] = useState(1);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listMarksHistory({
        exam_id: examId || undefined,
        course_offering_id: offeringId || undefined,
        exam_component_id: componentId || undefined,
        action: actionFilter || undefined,
        page,
        page_size: 20,
      });
      setRows(res.data || []);
      setMeta(res.meta || null);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load marks history."
      );
      setRows([]);
    } finally {
      setLoading(false);
    }
  }, [examId, offeringId, componentId, actionFilter, page]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  return (
    <Card>
      <CardHeader className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2">
            <History className="h-5 w-5 text-primary" />
            Marks Change History
          </CardTitle>
          <CardDescription>
            Immutable audit trail of marks entry, draft updates, workflow transitions, and controlled corrections.
          </CardDescription>
        </div>

        <div className="flex items-center gap-2">
          <Select
            aria-label="Filter by action"
            value={actionFilter}
            onChange={(e) => {
              setActionFilter(e.target.value);
              setPage(1);
            }}
            className="w-40"
          >
            <option value="">All Actions</option>
            {ACTIONS.map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </Select>
          <Button variant="outline" size="sm" onClick={() => void loadHistory()}>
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
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
          </div>
        ) : rows.length === 0 ? (
          <div className="rounded-lg border border-dashed border-border p-8 text-center text-sm text-muted-foreground">
            No marks change history records found for the selected scope.
          </div>
        ) : (
          <>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Timestamp</TableHead>
                  <TableHead>Student</TableHead>
                  <TableHead>Course / Component</TableHead>
                  <TableHead>Action</TableHead>
                  <TableHead>Marks Change</TableHead>
                  <TableHead>Status Transition</TableHead>
                  <TableHead>Reason</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((h) => (
                  <TableRow key={h.id}>
                    <TableCell className="whitespace-nowrap text-xs text-muted-foreground">
                      {formatDateTime(h.changed_at)}
                    </TableCell>
                    <TableCell>
                      <div className="text-sm font-medium">{h.student_name}</div>
                      <div className="font-mono text-xs text-muted-foreground">
                        {h.roll_number}
                      </div>
                    </TableCell>
                    <TableCell>
                      <div className="text-xs font-medium">{h.course_code}</div>
                      <div className="text-xs text-muted-foreground">
                        {h.component_name}
                      </div>
                    </TableCell>
                    <TableCell>
                      <Badge variant={getStatusBadgeTone(h.action)}>
                        {h.action}
                      </Badge>
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      <span>
                        {h.old_is_absent
                          ? "AB"
                          : h.old_marks !== null
                          ? h.old_marks
                          : "—"}
                      </span>{" "}
                      →{" "}
                      <span className="font-semibold text-foreground">
                        {h.new_is_absent
                          ? "AB"
                          : h.new_marks !== null
                          ? h.new_marks
                          : "—"}
                      </span>
                    </TableCell>
                    <TableCell className="text-xs">
                      {h.old_status || "—"} →{" "}
                      <span className="font-medium text-foreground">
                        {h.new_status || "—"}
                      </span>
                    </TableCell>
                    <TableCell className="max-w-xs truncate text-xs text-muted-foreground">
                      {h.reason || "—"}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>

            {meta && meta.total_pages > 1 && (
              <div className="mt-4 flex items-center justify-between border-t border-border pt-3 text-xs text-muted-foreground">
                <span>
                  Page {meta.page} of {meta.total_pages} ({meta.total} entries)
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
    </Card>
  );
}

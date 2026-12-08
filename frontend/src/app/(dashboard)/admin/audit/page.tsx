"use client";

import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw, Search, ShieldCheck } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { formatDateTime, getStatusBadgeTone } from "@/lib/formatters";
import type { AuditLogItem, PageMeta } from "@/lib/types";
import { useDebounce } from "@/hooks/use-debounce";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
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

export default function AuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [meta, setMeta] = useState<PageMeta | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const debouncedSearch = useDebounce(search, 250);
  const [statusFilter, setStatusFilter] = useState("");
  const [resourceFilter, setResourceFilter] = useState("");
  const [page, setPage] = useState(1);

  const [selectedLog, setSelectedLog] = useState<AuditLogItem | null>(null);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<AuditLogItem[]>("/admin/audit-logs", {
        params: {
          page,
          page_size: 25,
          search: debouncedSearch || undefined,
          status: statusFilter || undefined,
          resource_type: resourceFilter || undefined,
        },
      });
      setLogs(res.data || []);
      setMeta(res.meta || null);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load audit logs."
      );
      setLogs([]);
    } finally {
      setLoading(false);
    }
  }, [page, debouncedSearch, statusFilter, resourceFilter]);

  useEffect(() => {
    void loadLogs();
  }, [loadLogs]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
            <ShieldCheck className="h-6 w-6 text-primary" />
            Immutable Audit Logs
          </h1>
          <p className="text-sm text-muted-foreground">
            Append-only security, authentication, marks, result publication, and directory audit trail.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void loadLogs()}>
          <RefreshCw className="h-4 w-4" />
          Refresh
        </Button>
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
                placeholder="Search action, actor email, resource..."
                className="pl-8"
              />
            </div>
            <Select
              aria-label="Filter by resource type"
              value={resourceFilter}
              onChange={(e) => {
                setResourceFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Resource Types</option>
              <option value="auth">auth</option>
              <option value="profile">profile</option>
              <option value="user_role">user_role</option>
              <option value="student">student</option>
              <option value="faculty">faculty</option>
              <option value="exam">exam</option>
              <option value="marks">marks</option>
              <option value="result">result</option>
              <option value="result_publication">result_publication</option>
              <option value="revaluation_request">revaluation_request</option>
            </Select>
            <Select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Statuses</option>
              <option value="SUCCESS">SUCCESS</option>
              <option value="DENIED">DENIED</option>
              <option value="ERROR">ERROR</option>
            </Select>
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
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-10 w-full" />
              ))}
            </div>
          ) : logs.length === 0 ? (
            <div className="py-10 text-center text-sm text-muted-foreground">
              No audit events match your filter criteria.
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Timestamp</TableHead>
                  <TableHead>Action</TableHead>
                  <TableHead>Actor</TableHead>
                  <TableHead>Resource</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Details</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {logs.map((log) => (
                  <TableRow key={log.id}>
                    <TableCell className="whitespace-nowrap text-xs text-muted-foreground">
                      {formatDateTime(log.created_at)}
                    </TableCell>
                    <TableCell className="font-mono text-xs font-semibold">
                      {log.action}
                    </TableCell>
                    <TableCell className="text-xs">
                      <p className="font-medium">{log.actor_email || "System"}</p>
                      <p className="text-muted-foreground">{log.actor_role || "—"}</p>
                    </TableCell>
                    <TableCell className="text-xs">
                      <span className="font-medium">{log.resource_type}</span>
                      {log.resource_id && (
                        <p className="font-mono text-[11px] text-muted-foreground">
                          {log.resource_id.slice(0, 12)}...
                        </p>
                      )}
                    </TableCell>
                    <TableCell>
                      <Badge variant={getStatusBadgeTone(log.status)}>
                        {log.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setSelectedLog(log)}
                      >
                        Inspect
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}

          {meta && (
            <div className="mt-4 flex items-center justify-between text-xs text-muted-foreground">
              <span>
                Page {meta.page} of {meta.total_pages} ({meta.total} events)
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

      <Dialog
        open={Boolean(selectedLog)}
        onOpenChange={(open) => {
          if (!open) setSelectedLog(null);
        }}
      >
        <DialogContent onClose={() => setSelectedLog(null)}>
          <DialogHeader>
            <DialogTitle>{selectedLog?.action}</DialogTitle>
          </DialogHeader>
          {selectedLog && (
            <div className="mt-4 space-y-2 text-xs">
              <p>
                <strong>Timestamp:</strong> {formatDateTime(selectedLog.created_at)}
              </p>
              <p>
                <strong>Actor:</strong> {selectedLog.actor_email || "System"} (
                {selectedLog.actor_role || "—"})
              </p>
              <p>
                <strong>Resource:</strong> {selectedLog.resource_type} /{" "}
                {selectedLog.resource_id || "—"}
              </p>
              <p>
                <strong>IP Address:</strong> {selectedLog.ip_address || "—"}
              </p>
              <div>
                <strong>Metadata:</strong>
                <pre className="mt-1 max-h-60 overflow-auto rounded-md bg-muted p-3 font-mono text-[11px]">
                  {JSON.stringify(selectedLog.metadata, null, 2)}
                </pre>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

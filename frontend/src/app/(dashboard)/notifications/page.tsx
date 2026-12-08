"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Bell, CheckCheck, ExternalLink } from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { formatDateTime } from "@/lib/formatters";
import type { NotificationItem, PageMeta } from "@/lib/types";
import { useToast } from "@/hooks/use-toast";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";

export default function NotificationsPage() {
  const { toast } = useToast();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [meta, setMeta] = useState<PageMeta | null>(null);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [category, setCategory] = useState("");
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<NotificationItem[]>("/notifications", {
        params: {
          page,
          page_size: 20,
          unread_only: unreadOnly || undefined,
          category: category || undefined,
        },
      });
      setItems(res.data || []);
      setMeta(res.meta || null);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load notifications."
      );
    } finally {
      setLoading(false);
    }
  }, [page, unreadOnly, category]);

  useEffect(() => {
    void loadNotifications();
  }, [loadNotifications]);

  const handleMarkRead = async (id: string) => {
    try {
      await apiFetch(`/notifications/${id}/read`, { method: "PATCH" });
      await loadNotifications();
    } catch (err) {
      toast({
        title: "Action failed",
        description: err instanceof ApiError ? err.message : "Unable to update",
        variant: "destructive",
      });
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await apiFetch("/notifications/read-all", { method: "POST" });
      toast({ title: "All notifications marked as read", variant: "success" });
      await loadNotifications();
    } catch (err) {
      toast({
        title: "Action failed",
        description: err instanceof ApiError ? err.message : "Unable to update",
        variant: "destructive",
      });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
            <Bell className="h-6 w-6 text-primary" />
            Notifications
          </h1>
          <p className="text-sm text-muted-foreground">
            Result publications, marks workflow updates, and revaluation alerts.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void handleMarkAllRead()}>
          <CheckCheck className="h-4 w-4" />
          Mark All Read
        </Button>
      </div>

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3 pb-3">
          <CardTitle className="text-base">
            Inbox ({meta?.unread_count ?? 0} unread)
          </CardTitle>
          <div className="flex flex-wrap items-center gap-4">
            <div className="flex items-center gap-2">
              <Switch
                id="unread-only"
                checked={unreadOnly}
                onCheckedChange={(v) => {
                  setUnreadOnly(v);
                  setPage(1);
                }}
              />
              <Label htmlFor="unread-only">Unread only</Label>
            </div>
            <Select
              aria-label="Filter by category"
              className="w-44"
              value={category}
              onChange={(e) => {
                setCategory(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Categories</option>
              <option value="RESULT">RESULT</option>
              <option value="MARKS">MARKS</option>
              <option value="REVALUATION">REVALUATION</option>
              <option value="EXAM">EXAM</option>
              <option value="SYSTEM">SYSTEM</option>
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
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-16 w-full" />
              ))}
            </div>
          ) : items.length === 0 ? (
            <p className="py-10 text-center text-sm text-muted-foreground">
              No notifications found.
            </p>
          ) : (
            <div className="space-y-2.5">
              {items.map((n) => (
                <div
                  key={n.id}
                  className={`flex flex-wrap items-start justify-between gap-3 rounded-lg border p-4 ${
                    n.is_read
                      ? "border-border bg-card"
                      : "border-primary/30 bg-primary/5"
                  }`}
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-foreground">
                        {n.title}
                      </span>
                      <Badge variant="outline" className="text-[10px]">
                        {n.category}
                      </Badge>
                      {!n.is_read && <Badge variant="default">New</Badge>}
                    </div>
                    <p className="text-sm text-muted-foreground">{n.message}</p>
                    <p className="text-xs text-muted-foreground">
                      {formatDateTime(n.created_at)}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {n.link_url && (
                      <Link href={n.link_url}>
                        <Button size="sm" variant="outline">
                          Open <ExternalLink className="h-3.5 w-3.5" />
                        </Button>
                      </Link>
                    )}
                    {!n.is_read && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => void handleMarkRead(n.id)}
                      >
                        Mark read
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          {meta && meta.total_pages > 1 && (
            <div className="mt-4 flex items-center justify-between text-xs text-muted-foreground">
              <span>
                Page {meta.page} of {meta.total_pages}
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
    </div>
  );
}

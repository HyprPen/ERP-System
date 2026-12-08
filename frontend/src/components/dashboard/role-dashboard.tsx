"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Area,
  AreaChart,
} from "recharts";
import {
  Activity,
  ArrowRight,
  RefreshCw,
  TrendingUp,
} from "lucide-react";
import { apiFetch, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import type { DashboardChartSeries, DashboardSummary } from "@/lib/types";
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

const CHART_COLORS = [
  "#2563eb",
  "#10b981",
  "#f59e0b",
  "#8b5cf6",
  "#ec4899",
  "#06b6d4",
];

const CHART_METADATA: Record<
  string,
  { title: string; chart_type: DashboardChartSeries["chart_type"] }
> = {
  department_performance: {
    title: "Department Performance",
    chart_type: "bar",
  },
  marks_workflow: {
    title: "Marks Workflow Status",
    chart_type: "bar",
  },
  result_status_distribution: {
    title: "Result Status Distribution",
    chart_type: "pie",
  },
  audit_summary: {
    title: "Audit Event Summary",
    chart_type: "bar",
  },
  sgpa_trend: {
    title: "SGPA & CGPA Trend",
    chart_type: "line",
  },
  subject_performance: {
    title: "Subject Performance",
    chart_type: "bar",
  },
  ward_results: {
    title: "Ward Result Summary",
    chart_type: "bar",
  },
  course_progress: {
    title: "Course Marks Progress",
    chart_type: "bar",
  },
};

function formatChartTitle(key: string): string {
  return key
    .split("_")
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function normalizeCharts(
  charts: DashboardSummary["charts"] | undefined
): DashboardChartSeries[] {
  if (!charts) return [];
  if (Array.isArray(charts)) return charts;
  return Object.entries(charts).map(([key, rows]) => {
    const meta = CHART_METADATA[key];
    return {
      key,
      title: meta?.title || formatChartTitle(key),
      chart_type: meta?.chart_type || "bar",
      data: Array.isArray(rows) ? rows : [],
    };
  });
}

function renderChart(chart: DashboardChartSeries) {
  const data = chart.data || [];
  if (data.length === 0) {
    return (
      <div className="flex h-60 items-center justify-center text-xs text-muted-foreground">
        No data points available for this chart yet.
      </div>
    );
  }

  const sample = data[0];
  const keys = Object.keys(sample);
  const labelKey =
    keys.find((k) =>
      [
        "department",
        "course",
        "student",
        "semester",
        "exam",
        "status",
        "name",
        "label",
        "grade",
        "category",
        "date",
      ].includes(k)
    ) || keys[0];
  const valueKeys = keys.filter(
    (k) => k !== labelKey && typeof sample[k] === "number"
  );
  const primaryValueKey = valueKeys[0] || keys[1] || "value";

  const type = (chart.chart_type || "bar").toLowerCase();

  if (type === "pie") {
    return (
      <ResponsiveContainer width="100%" height={240}>
        <PieChart>
          <Pie
            data={data}
            dataKey={primaryValueKey}
            nameKey={labelKey}
            cx="50%"
            cy="50%"
            outerRadius={82}
            label
          >
            {data.map((_, index) => (
              <Cell
                key={`cell-${index}`}
                fill={CHART_COLORS[index % CHART_COLORS.length]}
              />
            ))}
          </Pie>
          <Tooltip />
        </PieChart>
      </ResponsiveContainer>
    );
  }

  if (type === "line") {
    return (
      <ResponsiveContainer width="100%" height={240}>
        <LineChart data={data}>
          <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
          <XAxis dataKey={labelKey} tick={{ fontSize: 12 }} />
          <YAxis tick={{ fontSize: 12 }} />
          <Tooltip />
          {(valueKeys.length > 0 ? valueKeys : [primaryValueKey]).map(
            (vk, idx) => (
              <Line
                key={vk}
                type="monotone"
                dataKey={vk}
                stroke={CHART_COLORS[idx % CHART_COLORS.length]}
                strokeWidth={2}
                dot={{ r: 3 }}
              />
            )
          )}
        </LineChart>
      </ResponsiveContainer>
    );
  }

  if (type === "area") {
    return (
      <ResponsiveContainer width="100%" height={240}>
        <AreaChart data={data}>
          <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
          <XAxis dataKey={labelKey} tick={{ fontSize: 12 }} />
          <YAxis tick={{ fontSize: 12 }} />
          <Tooltip />
          <Area
            type="monotone"
            dataKey={primaryValueKey}
            stroke={CHART_COLORS[0]}
            fill={CHART_COLORS[0]}
            fillOpacity={0.18}
          />
        </AreaChart>
      </ResponsiveContainer>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data}>
        <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
        <XAxis dataKey={labelKey} tick={{ fontSize: 12 }} />
        <YAxis tick={{ fontSize: 12 }} />
        <Tooltip />
        {(valueKeys.length > 0 ? valueKeys : [primaryValueKey]).map(
          (vk, idx) => (
            <Bar
              key={vk}
              dataKey={vk}
              fill={CHART_COLORS[idx % CHART_COLORS.length]}
              radius={[4, 4, 0, 0]}
            />
          )
        )}
      </BarChart>
    </ResponsiveContainer>
  );
}

export function RoleDashboard() {
  const { user } = useAuth();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadSummary = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<DashboardSummary>("/dashboard/summary");
      setSummary(res.data);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Unable to load dashboard summary.");
      }
      setSummary(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSummary();
  }, [loadSummary]);

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <Skeleton className="h-8 w-64" />
          <Skeleton className="h-9 w-28" />
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-28 w-full rounded-xl" />
          ))}
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          <Skeleton className="h-72 w-full rounded-xl" />
          <Skeleton className="h-72 w-full rounded-xl" />
        </div>
      </div>
    );
  }

  const normalizedCharts = normalizeCharts(summary?.charts);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Welcome back, {user?.full_name}
          </h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <span>Role workspace:</span>
            {(user?.roles || []).map((r) => (
              <Badge key={r} variant="secondary">
                {r}
              </Badge>
            ))}
          </div>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void loadSummary()}
        >
          <RefreshCw className="h-4 w-4" />
          Refresh
        </Button>
      </div>

      {error && (
        <Alert variant="destructive" title="Dashboard summary unavailable">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span>{error}</span>
            <Button
              size="sm"
              variant="outline"
              onClick={() => void loadSummary()}
            >
              Retry
            </Button>
          </div>
        </Alert>
      )}

      {!error && summary && (
        <>
          {/* KPI Cards */}
          {summary.kpis && summary.kpis.length > 0 ? (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {summary.kpis.map((kpi, idx) => (
                <Card key={`${kpi.label}-${idx}`}>
                  <CardHeader className="flex flex-row items-center justify-between pb-2">
                    <CardDescription className="text-xs font-medium uppercase tracking-wide">
                      {kpi.label}
                    </CardDescription>
                    <TrendingUp className="h-4 w-4 text-primary" />
                  </CardHeader>
                  <CardContent>
                    <div className="tabular-nums text-2xl font-bold">
                      {kpi.value}
                    </div>
                    {kpi.subtitle && (
                      <p className="mt-1 text-xs text-muted-foreground">
                        {kpi.subtitle}
                      </p>
                    )}
                    {kpi.trend && (
                      <p className="mt-1 text-xs font-medium text-emerald-600 dark:text-emerald-400">
                        {kpi.trend}
                      </p>
                    )}
                  </CardContent>
                </Card>
              ))}
            </div>
          ) : (
            <Card>
              <CardContent className="flex items-center gap-3 py-6 text-sm text-muted-foreground">
                <Activity className="h-5 w-5 text-primary" />
                No KPI metrics reported for your current scope yet.
              </CardContent>
            </Card>
          )}

          {/* Charts */}
          {normalizedCharts.length > 0 && (
            <div className="grid gap-4 lg:grid-cols-2">
              {normalizedCharts.map((chart) => (
                <Card key={chart.key}>
                  <CardHeader>
                    <CardTitle>{chart.title}</CardTitle>
                  </CardHeader>
                  <CardContent>{renderChart(chart)}</CardContent>
                </Card>
              ))}
            </div>
          )}

          {/* Pending Actions */}
          {summary.pending_actions && summary.pending_actions.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Pending Actions & Workflows</CardTitle>
                <CardDescription>
                  Direct operational queues requiring attention in your scope.
                </CardDescription>
              </CardHeader>
              <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {summary.pending_actions.map((act, idx) => (
                  <Link
                    key={`${act.href}-${idx}`}
                    href={act.href}
                    className="flex items-center justify-between rounded-lg border border-border p-3.5 transition-colors hover:bg-accent"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold">
                        {act.title}
                      </p>
                      {act.description && (
                        <p className="truncate text-xs text-muted-foreground">
                          {act.description}
                        </p>
                      )}
                    </div>
                    <div className="ml-2 flex items-center gap-2">
                      {typeof act.count === "number" && (
                        <Badge variant="default" className="tabular-nums">
                          {act.count}
                        </Badge>
                      )}
                      <ArrowRight className="h-4 w-4 text-muted-foreground" />
                    </div>
                  </Link>
                ))}
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}

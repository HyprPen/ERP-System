export function formatDate(value?: string | null): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return new Intl.DateTimeFormat("en-IN", {
    year: "numeric",
    month: "short",
    day: "2-digit",
  }).format(d);
}

export function formatDateTime(value?: string | null): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return new Intl.DateTimeFormat("en-IN", {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
}

export function formatDecimal(
  value?: number | string | null,
  decimals = 2
): string {
  if (value === null || value === undefined || value === "") return "—";
  const num = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(num)) return String(value);
  return num.toFixed(decimals);
}

export function getInitials(name?: string | null): string {
  if (!name) return "CC";
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "CC";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export type BadgeTone =
  | "default"
  | "secondary"
  | "success"
  | "warning"
  | "destructive"
  | "outline";

export function getStatusBadgeTone(status?: string | null): BadgeTone {
  const s = (status || "").toUpperCase();
  if (
    [
      "ACTIVE",
      "PUBLISHED",
      "APPROVED",
      "VERIFIED",
      "LOCKED",
      "PASS",
      "PROMOTED",
      "COMPLETED",
      "SUCCESS",
      "TRUE",
    ].includes(s)
  ) {
    return "success";
  }
  if (
    [
      "DRAFT",
      "PENDING",
      "UNDER_REVIEW",
      "SUBMITTED",
      "CALCULATED",
      "PROBATION",
      "PLANNED",
      "PLANNED_EXTENSION",
      "WITHHELD",
      "INCOMPLETE",
    ].includes(s)
  ) {
    return "warning";
  }
  if (
    [
      "SUSPENDED",
      "FAIL",
      "REJECTED",
      "DENIED",
      "ERROR",
      "FAILED",
      "DEBARRED",
      "MALPRACTICE",
      "ABSENT",
      "DETAINED",
      "WITHDRAWN",
    ].includes(s)
  ) {
    return "destructive";
  }
  if (["ARCHIVED", "INACTIVE", "CLOSED"].includes(s)) {
    return "secondary";
  }
  return "outline";
}

import type { ApiEnvelope, ApiErrorPayload } from "./types";

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "/api/v1"
).replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;
  code: string;
  details: unknown;
  requestId?: string;

  constructor(
    message: string,
    status: number,
    code = "API_ERROR",
    details: unknown = [],
    requestId?: string
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

export function buildQueryString(
  params?: Record<string, string | number | boolean | null | undefined>
): string {
  if (!params) return "";
  const sp = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (val === undefined || val === null || val === "") continue;
    sp.set(key, String(val));
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

function buildUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path;
  if (path.startsWith("/api/v1")) return path;
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalized}`;
}

let refreshPromise: Promise<boolean> | null = null;

async function attemptTokenRefresh(): Promise<boolean> {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    try {
      const res = await fetch(buildUrl("/auth/refresh"), {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
      });
      return res.ok;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

async function parseErrorResponse(res: Response): Promise<ApiError> {
  let payload: Partial<ApiErrorPayload> | null = null;
  try {
    payload = (await res.json()) as Partial<ApiErrorPayload>;
  } catch {
    payload = null;
  }

  if (payload?.error) {
    return new ApiError(
      payload.error.message || `Request failed (${res.status})`,
      res.status,
      payload.error.code || "API_ERROR",
      payload.error.details ?? [],
      payload.request_id
    );
  }

  return new ApiError(
    res.statusText || `Request failed with status ${res.status}`,
    res.status,
    `HTTP_${res.status}`
  );
}

export interface ApiRequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  params?: Record<string, string | number | boolean | null | undefined>;
  skipAuthRefresh?: boolean;
}

export async function apiFetch<T>(
  path: string,
  options: ApiRequestOptions = {}
): Promise<ApiEnvelope<T>> {
  const { body, params, skipAuthRefresh = false, headers, ...rest } = options;
  const url = `${buildUrl(path)}${buildQueryString(params)}`;

  const reqHeaders = new Headers(headers);
  let serializedBody: BodyInit | undefined;
  if (body instanceof FormData) {
    serializedBody = body;
  } else if (body !== undefined) {
    if (!reqHeaders.has("Content-Type")) {
      reqHeaders.set("Content-Type", "application/json");
    }
    serializedBody = typeof body === "string" ? body : JSON.stringify(body);
  }

  const doFetch = () =>
    fetch(url, {
      ...rest,
      headers: reqHeaders,
      body: serializedBody,
      credentials: "include",
    });

  let res = await doFetch();

  const isAuthEndpoint =
    path.includes("/auth/login") ||
    path.includes("/auth/refresh") ||
    path.includes("/auth/register");

  if (res.status === 401 && !skipAuthRefresh && !isAuthEndpoint) {
    const refreshed = await attemptTokenRefresh();
    if (refreshed) {
      res = await doFetch();
    }
  }

  if (!res.ok) {
    throw await parseErrorResponse(res);
  }

  if (res.status === 204) {
    return { data: undefined as T };
  }

  return (await res.json()) as ApiEnvelope<T>;
}

export async function apiUpload<T>(
  path: string,
  formData: FormData,
  options: Omit<ApiRequestOptions, "body" | "method"> = {}
): Promise<ApiEnvelope<T>> {
  return apiFetch<T>(path, {
    ...options,
    method: "POST",
    body: formData,
  });
}

export async function apiDownload(
  path: string,
  filenameFallback = "export",
  params?: Record<string, string | number | boolean | null | undefined>
): Promise<void> {
  const url = `${buildUrl(path)}${buildQueryString(params)}`;

  const fetchAndRead = async (): Promise<{ blob: Blob; filename: string }> => {
    let res = await fetch(url, {
      method: "GET",
      credentials: "include",
    });
    if (res.status === 401) {
      const refreshed = await attemptTokenRefresh();
      if (refreshed) {
        res = await fetch(url, {
          method: "GET",
          credentials: "include",
        });
      }
    }
    if (!res.ok) {
      throw await parseErrorResponse(res);
    }
    const buffer = await res.arrayBuffer();
    const contentType =
      res.headers.get("Content-Type") || "application/octet-stream";
    const blob = new Blob([buffer], { type: contentType });
    const disposition = res.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="?([^"]+)"?/i);
    const filename = match?.[1] || filenameFallback;
    return { blob, filename };
  };

  let result: { blob: Blob; filename: string };
  try {
    result = await fetchAndRead();
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    result = await fetchAndRead();
  }

  const objectUrl = URL.createObjectURL(result.blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = result.filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 10_000);
}

import type {
  AlertsData,
  Company,
  CompanyCreatePayload,
  Comprobante,
  DashboardData,
  JobRun,
  PaginatedResponse,
  PaymentAllocation,
  ReviewQueueItem,
  UserProfile,
  Voucher,
  VoucherFileStatus,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

export class ApiError extends Error {
  readonly status: number;
  readonly payload: unknown;

  constructor(status: number, message: string, payload?: unknown) {
    super(message);
    this.status = status;
    this.payload = payload;
  }
}

export function isAbortError(err: unknown): boolean {
  return err instanceof DOMException && err.name === "AbortError";
}

function getCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2] ?? "") : null;
}

async function ensureCsrfToken(): Promise<string> {
  const existing = getCookie("csrftoken");
  if (existing) return existing;
  const res = await fetch(`${API_BASE}/auth/csrf/`, { credentials: "include" });
  const data = (await res.json()) as { csrfToken?: string };
  return data.csrfToken ?? getCookie("csrftoken") ?? "";
}

function extractErrorMessage(payload: unknown, fallback: string): string {
  if (typeof payload === "object" && payload !== null) {
    if ("detail" in payload && typeof (payload as { detail: unknown }).detail === "string") {
      return (payload as { detail: string }).detail;
    }
    const entries = Object.entries(payload as Record<string, unknown>);
    if (entries.length > 0) {
      const [field, msgs] = entries[0]!;
      if (Array.isArray(msgs) && msgs.length > 0) {
        return `${field}: ${String(msgs[0])}`;
      }
      return `${field}: ${String(msgs)}`;
    }
  }
  return fallback;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);

  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const token = await ensureCsrfToken();
    if (token) headers.set("X-CSRFToken", token);
  }
  if (!(init.body instanceof FormData) && init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    method,
    headers,
    credentials: "include",
  });

  if (!res.ok) {
    let payload: unknown = null;
    try {
      payload = await res.json();
    } catch {
      payload = null;
    }
    throw new ApiError(res.status, extractErrorMessage(payload, `Error HTTP ${res.status}`), payload);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

function toQuery(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && String(value).trim()) search.set(key, String(value).trim());
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

export const api = {
  // Auth
  login: (username: string, password: string) =>
    request<UserProfile>("/auth/login/", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  logout: () => request<{ detail: string }>("/auth/logout/", { method: "POST" }),
  me: () => request<UserProfile>("/auth/me/"),

  // Companies
  listCompanies: () => request<Company[]>("/companies/"),
  createCompany: (payload: CompanyCreatePayload) =>
    request<Company>("/companies/", { method: "POST", body: JSON.stringify(payload) }),
  updateCompany: (companyId: number, payload: Partial<CompanyCreatePayload>) =>
    request<Company>(`/companies/${companyId}/`, { method: "PATCH", body: JSON.stringify(payload) }),

  // Dashboard & Alerts
  getDashboard: (companyId: number, periodo?: string, signal?: AbortSignal) =>
    request<DashboardData>(`/companies/${companyId}/dashboard/${toQuery({ periodo })}`, { signal }),
  getAlerts: (companyId: number, signal?: AbortSignal) =>
    request<AlertsData>(`/companies/${companyId}/alerts/`, { signal }),

  // Comprobantes (paginado)
  listComprobantes: (
    companyId: number,
    filters: {
      registro?: string;
      periodo?: string;
      estado_pago?: string;
      moneda?: string;
      q?: string;
      page?: number;
      page_size?: number;
    } = {},
    signal?: AbortSignal
  ) =>
    request<PaginatedResponse<Comprobante>>(
      `/companies/${companyId}/comprobantes/${toQuery(filters)}`,
      { signal }
    ),

  // Vouchers (paginado + upload async)
  listVouchers: (
    companyId: number,
    filters: {
      direccion?: string;
      estado_conciliacion?: string;
      entidad?: string;
      q?: string;
      page?: number;
      page_size?: number;
    } = {},
    signal?: AbortSignal
  ) =>
    request<PaginatedResponse<Voucher>>(`/companies/${companyId}/vouchers/${toQuery(filters)}`, {
      signal,
    }),
  uploadVoucher: (companyId: number, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return request<VoucherFileStatus>(`/companies/${companyId}/vouchers/upload/`, {
      method: "POST",
      body: formData,
    });
  },
  getVoucherFileStatus: (companyId: number, fileId: number, signal?: AbortSignal) =>
    request<VoucherFileStatus>(`/companies/${companyId}/vouchers/files/${fileId}/`, { signal }),

  // Review Queue (con control optimista version)
  listReviewQueue: (companyId: number, includeResolved = false, signal?: AbortSignal) =>
    request<ReviewQueueItem[]>(
      `/companies/${companyId}/review-queue/${toQuery({ resuelto: includeResolved ? "true" : "false" })}`,
      { signal }
    ),
  reconcileReviewItem: (
    companyId: number,
    itemId: number,
    payload: { comprobante_id: number; monto_aplicado: string; version: number; observacion?: string }
  ) =>
    request<PaymentAllocation>(`/companies/${companyId}/review-queue/${itemId}/reconcile/`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  resolveReviewItem: (companyId: number, itemId: number, version: number) =>
    request<{ id: number; resuelto: boolean; version: number }>(
      `/companies/${companyId}/review-queue/${itemId}/resolve/`,
      { method: "POST", body: JSON.stringify({ version }) }
    ),

  // Allocations
  listAllocations: (companyId: number, onlyActive = false, signal?: AbortSignal) =>
    request<PaymentAllocation[]>(
      `/companies/${companyId}/allocations/${toQuery({ only_active: onlyActive ? "true" : undefined })}`,
      { signal }
    ),
  cancelAllocation: (companyId: number, allocationId: number, motivo: string) =>
    request<PaymentAllocation>(`/companies/${companyId}/allocations/${allocationId}/cancel/`, {
      method: "POST",
      body: JSON.stringify({ motivo }),
    }),

  // Jobs async
  triggerJob: (companyId: number, job: "sire" | "vouchers" | "reconcile", periodo?: string) =>
    request<JobRun>(`/companies/${companyId}/jobs/trigger/`, {
      method: "POST",
      body: JSON.stringify(periodo ? { job, periodo } : { job }),
    }),
  getJobRun: (companyId: number, runId: number, signal?: AbortSignal) =>
    request<JobRun>(`/companies/${companyId}/jobs/runs/${runId}/`, { signal }),

  // Reporte Excel
  excelReportUrl: (
    companyId: number,
    filters: { periodo?: string; registro?: string; estado_pago?: string; moneda?: string } = {}
  ) => `${API_BASE}/companies/${companyId}/reports/excel/${toQuery(filters)}`,
};

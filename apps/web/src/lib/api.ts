export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_email_verified: boolean;
  is_platform_owner: boolean;
}

export interface Organization {
  id: string;
  name: string;
  slug: string;
  plan: string;
  role: string;
}

export interface Project {
  id: string;
  organization_id: string;
  name: string;
  description: string | null;
  client_name: string | null;
  project_type: string;
  status: string;
  processing_rules: Record<string, unknown>;
  enrichment_settings: Record<string, unknown>;
  ai_settings: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface Dataset {
  id: string;
  project_id: string;
  name: string;
  filename: string;
  file_format: string;
  size_bytes: number;
  row_count: number;
  columns: Record<string, unknown>[];
  status: string;
  error_message: string | null;
  created_at: string;
}

export interface Job {
  id: string;
  project_id: string;
  dataset_id: string | null;
  job_type: string;
  status: string;
  progress_percent: number;
  total_rows: number;
  processed_rows: number;
  qualified_count: number;
  rejected_count: number;
  review_count: number;
  error_count: number;
  error_message: string | null;
  created_at: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface DecisionSummary {
  total: number;
  processed: number;
  qualified: number;
  rejected: number;
  review: number;
  error: number;
}

export interface RecordItem {
  id: string;
  dataset_id: string;
  row_number: number;
  status: string;
  decision: string | null;
  decision_reason: string | null;
  confidence: number | null;
  failed_rules: string[] | null;
  duplicate_reason: string | null;
  original_data: Record<string, unknown>;
  normalized_data: Record<string, unknown> | null;
  evidence: Record<string, unknown> | null;
}

export interface Review {
  id: string;
  record_id: string;
  status: string;
  original_decision: string;
  final_decision: string | null;
  review_note: string | null;
  created_at: string | null;
  record: RecordItem;
}

export interface Export {
  id: string;
  project_id: string;
  dataset_id: string | null;
  file_format: string;
  status: string;
  row_count: number;
  filters: Record<string, unknown>;
  completed_at: string | null;
  error_message: string | null;
  download_url: string | null;
  created_at: string | null;
}

export interface Usage {
  records_processed: number;
  ai_cost_usd: number;
  exports: number;
  by_type: Record<string, number>;
}

export interface ApiKey {
  id: string;
  name: string;
  prefix: string;
  last_used_at: string | null;
  is_active: boolean;
  created_at: string;
}

export interface Webhook {
  id: string;
  name: string;
  url: string;
  events: string[];
  is_active: boolean;
  last_delivery_at: string | null;
}

export interface AuditLog {
  id: string;
  actor: string | null;
  action: string;
  resource_type: string | null;
  resource_id: string | null;
  details: Record<string, unknown> | null;
  ip: string | null;
  created_at: string | null;
}

const ORG_STORAGE_KEY = "dq_org_id";

export function getOrgId(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(ORG_STORAGE_KEY);
}

export function setOrgId(orgId: string | null): void {
  if (typeof window === "undefined") return;
  if (orgId) window.localStorage.setItem(ORG_STORAGE_KEY, orgId);
  else window.localStorage.removeItem(ORG_STORAGE_KEY);
}

async function parseError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) {
      return body.detail.map((d: { msg?: string }) => d.msg ?? "invalid input").join("; ");
    }
    return body.message ?? `Request failed (${res.status})`;
  } catch {
    return `Request failed (${res.status})`;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  timeoutMs = 30000,
): Promise<T> {
  const headers = new Headers(options.headers);
  const orgId = getOrgId();
  if (orgId) headers.set("X-Organization-Id", orgId);
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let res: Response;
  try {
    res = await fetch(path, { ...options, headers, signal: controller.signal, credentials: "same-origin" });
  } catch (err) {
    throw new ApiError(0, err instanceof Error && err.name === "AbortError" ? "Request timed out" : "Network error");
  } finally {
    clearTimeout(timer);
  }

  if (!res.ok) {
    throw new ApiError(res.status, await parseError(res));
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export function fmtDate(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function fmtBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
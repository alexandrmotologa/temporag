import type {
  AuditEvent,
  DiffApiResponse,
  HealthResponse,
  PublishCommitResponse,
  PublishPreviewResponse,
  QueryResponse,
  TimelineResponse,
} from "./types";

const WORKSPACE_STORAGE_KEY = "temporag_workspace_id";

export function getClientWorkspaceId(): string {
  if (typeof window === "undefined") {
    return "demo-archive";
  }
  let existing = window.localStorage.getItem(WORKSPACE_STORAGE_KEY);
  if (!existing || existing.length < 8) {
    const rand = Math.random().toString(36).slice(2, 10);
    existing = `ws-${rand}`;
    window.localStorage.setItem(WORKSPACE_STORAGE_KEY, existing);
  }
  return existing;
}

async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  workspaceOverride?: string,
): Promise<T> {
  const ws = workspaceOverride || getClientWorkspaceId();
  const headers = new Headers(options.headers);
  headers.set("X-Workspace-Id", ws);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(path, {
    ...options,
    headers,
    cache: "no-store",
  });

  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    try {
      const errBody = await resp.json();
      if (errBody && typeof errBody.detail === "string") {
        detail = errBody.detail;
      }
    } catch {
      // Fallback to status message
    }
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/api/health");
}

export function fetchTimeline(): Promise<TimelineResponse> {
  return apiRequest<TimelineResponse>("/api/timeline");
}

export function runQuery(payload: {
  question: string;
  as_of_date?: string | null;
  ignore_text_anchor?: boolean;
  compare_naive: boolean;
  compare_date_a?: string | null;
  compare_date_b?: string | null;
  alpha: number;
  half_life_days: number;
  limit?: number;
  known_at?: string | null;
}): Promise<QueryResponse> {
  return apiRequest<QueryResponse>("/api/query", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchDiff(payload: {
  doc_slug: string;
  from_version: string;
  to_version: string;
}): Promise<DiffApiResponse> {
  return apiRequest<DiffApiResponse>("/api/diff", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function previewPublish(payload: {
  doc_slug: string;
  title: string;
  category: string;
  owner_team: string;
  effective_date: string;
  summary: string;
  change_note: string;
  body_markdown: string;
}): Promise<PublishPreviewResponse> {
  return apiRequest<PublishPreviewResponse>("/api/publish/preview", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function commitPublish(payload: {
  doc_slug: string;
  title: string;
  category: string;
  owner_team: string;
  effective_date: string;
  summary: string;
  change_note: string;
  body_markdown: string;
  author_name: string;
  confirm_cutover: boolean;
}): Promise<PublishCommitResponse> {
  return apiRequest<PublishCommitResponse>("/api/publish", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchAudit(limit = 20): Promise<{ workspace_id: string; events: AuditEvent[] }> {
  return apiRequest(`/api/audit?limit=${limit}`);
}

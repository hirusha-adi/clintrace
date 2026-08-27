import type {
  ApiError,
  DocumentFilters,
  DocumentListResponse,
  DocumentOut,
  EvaluationSummary,
  FeedbackRequest,
  HealthResponse,
  IngestionJobOut,
  QueryRequest,
  QueryResponse,
  RetrieveRequest,
  RuntimeSettingsOut,
  SourceOut,
  StatusResponse,
  ChunkOut,
} from "./types";

export const API_BASE = "http://127.0.0.1:8000/api/v1";

export class ApiRequestError extends Error {
  status: number;
  body: ApiError | string;

  constructor(status: number, body: ApiError | string) {
    const message =
      typeof body === "string"
        ? body
        : body.detail || `Request failed with status ${status}`;
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.body = body;
  }
}

async function parseJson<T>(response: Response): Promise<T> {
  const text = await response.text();
  if (!text) {
    return {} as T;
  }
  return JSON.parse(text) as T;
}

async function request<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let body: ApiError | string;
    try {
      body = await parseJson<ApiError>(response);
    } catch {
      body = response.statusText || "Unknown error";
    }
    throw new ApiRequestError(response.status, body);
  }

  return parseJson<T>(response);
}

function toQuery(params: Record<string, string | number | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

export async function getHealth(): Promise<HealthResponse> {
  return request<HealthResponse>("/health");
}

export async function getStatus(): Promise<StatusResponse> {
  return request<StatusResponse>("/status");
}

export async function postQuery(
  body: QueryRequest,
  signal?: AbortSignal,
): Promise<QueryResponse> {
  return request<QueryResponse>("/query", {
    method: "POST",
    body: JSON.stringify(body),
    signal,
  });
}

export type StreamEvent =
  | { type: "meta"; query_id: string }
  | {
      type: "log";
      stage: string;
      message: string;
      level?: string;
      event?: string;
      latency_ms?: number;
      [key: string]: unknown;
    }
  | { type: "thinking"; text: string }
  | { type: "token"; text: string }
  | { type: "evidence"; evidence: QueryResponse["evidence"] }
  | { type: "synthesis"; synthesis: QueryResponse["synthesis"] }
  | { type: "done"; latency_ms?: number; response: QueryResponse }
  | { type: "error"; detail: string };

export async function streamQuery(
  body: QueryRequest,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(`${API_BASE}/query/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify(body),
    signal,
  });

  if (!response.ok) {
    let detail = response.statusText || "Stream request failed";
    try {
      const err = await parseJson<ApiError>(response);
      if (typeof err === "object" && err && "detail" in err && err.detail) {
        detail = String(err.detail);
      }
    } catch {
      /* ignore */
    }
    throw new ApiRequestError(response.status, detail);
  }

  if (!response.body) {
    throw new Error("No response body for stream");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split("\n\n");
    buffer = chunks.pop() ?? "";
    for (const chunk of chunks) {
      const lines = chunk.split("\n");
      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        const raw = line.slice(6).trim();
        if (!raw) continue;
        try {
          onEvent(JSON.parse(raw) as StreamEvent);
        } catch {
          /* ignore malformed SSE frames */
        }
      }
    }
  }
}

export async function postRetrieve(body: RetrieveRequest): Promise<QueryResponse> {
  return request<QueryResponse>("/retrieve", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function listDocuments(filters: DocumentFilters = {}): Promise<DocumentListResponse> {
  const qs = toQuery({
    q: filters.q,
    source_id: filters.source_id,
    jurisdiction: filters.jurisdiction,
    document_type: filters.document_type,
    evidence_type: filters.evidence_type,
    status: filters.status,
    limit: filters.limit ?? 50,
    offset: filters.offset ?? 0,
  });
  return request<DocumentListResponse>(`/documents${qs}`);
}

export async function getDocument(documentId: string): Promise<DocumentOut> {
  return request<DocumentOut>(`/documents/${encodeURIComponent(documentId)}`);
}

export async function getDocumentChunks(documentId: string): Promise<ChunkOut[]> {
  return request<ChunkOut[]>(`/documents/${encodeURIComponent(documentId)}/chunks`);
}

export async function listSources(): Promise<SourceOut[]> {
  return request<SourceOut[]>("/sources");
}

export async function getSource(sourceId: string): Promise<SourceOut> {
  return request<SourceOut>(`/sources/${encodeURIComponent(sourceId)}`);
}

export async function listIngestionJobs(): Promise<IngestionJobOut[]> {
  return request<IngestionJobOut[]>("/ingestion/jobs");
}

export async function getIngestionJob(jobId: string): Promise<IngestionJobOut> {
  return request<IngestionJobOut>(`/ingestion/jobs/${encodeURIComponent(jobId)}`);
}

export async function postFeedback(body: FeedbackRequest): Promise<{ ok: boolean }> {
  return request<{ ok: boolean }>("/feedback", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function getSettings(): Promise<RuntimeSettingsOut> {
  return request<RuntimeSettingsOut>("/settings");
}

export async function updateSettings(
  patch: Partial<RuntimeSettingsOut>,
): Promise<RuntimeSettingsOut> {
  return request<RuntimeSettingsOut>("/settings", {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
}

export async function getEvaluationLatest(): Promise<EvaluationSummary> {
  return request<EvaluationSummary>("/evaluation/latest");
}

export function formatApiError(error: unknown): string {
  if (error instanceof ApiRequestError) {
    return error.message;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return "An unexpected error occurred";
}

export function isNetworkError(error: unknown): boolean {
  return error instanceof TypeError && /fetch|network/i.test(error.message);
}

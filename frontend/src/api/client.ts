import type {
  FollowupRequest,
  FollowupResponse,
  HealthResponse,
  IntakeRequest,
  JobCreated,
  LibraryCard,
  LibraryCardDetail,
  LibraryFilters,
  NarrateResponse,
  TranscribeResponse,
} from "./types";
import { apiUrl, isMockMode } from "./config";
import {
  installMockEventSource,
  mockGetCard,
  mockGetHealth,
  mockJobEventsUrl,
  mockListLibrary,
  mockListFollowups,
  mockStartFollowup,
  mockNarrateCard,
  mockStartJob,
  mockTranscribeAudio,
} from "./mock";

const BASE = "/api";

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function readDetail(res: Response): Promise<string> {
  const fallback = `Request failed (${res.status})`;
  try {
    const body: unknown = await res.json();
    if (body && typeof body === "object" && "detail" in body) {
      const detail = (body as { detail: unknown }).detail;
      if (typeof detail === "string" && detail.trim()) return detail;
      if (detail !== undefined && detail !== null) return JSON.stringify(detail);
    }
  } catch {
    // body was not JSON; use the fallback
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(apiUrl(`${BASE}${path}`), init);
  } catch {
    throw new ApiError("Could not reach the server. Check that the backend is running.", 0);
  }
  if (!res.ok) {
    throw new ApiError(await readDetail(res), res.status);
  }
  return (await res.json()) as T;
}

/** Submits a source for processing and returns the job id. */
export async function startJob(req: IntakeRequest): Promise<string> {
  if (isMockMode()) {
    installMockEventSource();
    return mockStartJob(req);
  }
  let created: JobCreated;
  if (req.kind === "file") {
    const form = new FormData();
    form.append("file", req.file);
    form.append("mode", req.mode);
    if (req.research_depth) form.append("research_depth", req.research_depth);
    if (req.note) form.append("note", req.note);
    created = await request<JobCreated>("/process-file", { method: "POST", body: form });
  } else {
    created = await request<JobCreated>("/process", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mode: req.mode,
        source_type: req.source_type,
        content: req.content,
        ...(req.research_depth ? { research_depth: req.research_depth } : {}),
        ...(req.note ? { note: req.note } : {}),
      }),
    });
  }
  return created.job_id;
}

export function libraryQuery(filters: LibraryFilters, limit?: number, offset = 0): string {
  const params = new URLSearchParams();
  if (filters.mode !== "all") params.set("mode", filters.mode);
  if (filters.source !== "all") params.set("source_type", filters.source);
  const q = filters.q.trim();
  if (q) params.set("q", q);
  if (limit !== undefined) { params.set("limit", String(limit)); params.set("offset", String(offset)); }
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

export function listLibrary(filters: LibraryFilters, limit?: number, offset = 0): Promise<LibraryCard[]> {
  if (isMockMode()) return mockListLibrary(filters, limit, offset);
  return request<LibraryCard[]>(`/library${libraryQuery(filters, limit, offset)}`);
}

export function listFollowups(parent: string, limit = 20, offset = 0): Promise<LibraryCard[]> {
  if (isMockMode()) return mockListFollowups(parent, limit, offset);
  return request(`/library/${encodeURIComponent(parent)}/followups?limit=${limit}&offset=${offset}`);
}

export function startFollowup(parent: string, input: FollowupRequest): Promise<FollowupResponse> {
  if (isMockMode()) {
    installMockEventSource();
    return mockStartFollowup(parent, input);
  }
  return request(`/library/${encodeURIComponent(parent)}/followups`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(input),
  });
}

export function getCard(id: string): Promise<LibraryCardDetail> {
  if (isMockMode()) return mockGetCard(id);
  return request<LibraryCardDetail>(`/library/${encodeURIComponent(id)}`);
}

export function narrateCard(id: string): Promise<NarrateResponse> {
  if (isMockMode()) return mockNarrateCard();
  return request<NarrateResponse>(`/library/${encodeURIComponent(id)}/narrate`, {
    method: "POST",
  });
}

export function transcribeAudio(blob: Blob): Promise<TranscribeResponse> {
  if (isMockMode()) return mockTranscribeAudio();
  const form = new FormData();
  form.append("audio", blob, "recording.webm");
  return request<TranscribeResponse>("/transcribe", { method: "POST", body: form });
}

export function getHealth(): Promise<HealthResponse> {
  if (isMockMode()) return mockGetHealth();
  return request<HealthResponse>("/health");
}

export function jobEventsUrl(jobId: string): string {
  if (isMockMode()) return mockJobEventsUrl(jobId);
  return apiUrl(`${BASE}/jobs/${encodeURIComponent(jobId)}/events`);
}

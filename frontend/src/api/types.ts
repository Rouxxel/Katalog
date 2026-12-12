// Mirrors the backend contract (snake_case on the wire). Keep in sync with backend/src/models/card_models.py.

export type CardMode = "explain" | "verify";
export type ResearchDepth = "standard" | "scholarly";
export type SourceType = "text" | "url" | "pdf" | "docx" | "youtube" | "voice" | "image";
export type VerdictStatus =
  | "VERIFIED"
  | "MOSTLY_ACCURATE"
  | "DISPUTED"
  | "MISLEADING"
  | "UNVERIFIED";

export interface SourceCitation {
  id: number;
  title: string;
  url: string;
  domain: string;
  snippet: string;
  doi?: string | null;
  publication_year?: number | null;
  publication_type?: string | null;
  venue?: string | null;
  evidence_level?: "abstract" | "web_excerpt" | null;
}

export interface FactClaimResult {
  claim: string;
  verdict: VerdictStatus;
  explanation: string;
  citation_ids: number[];
}

export interface ExplanationSections {
  mental_model: string;
  deep_dive: string;
  nuances_and_misconceptions: string;
  curiosity_prompt: string;
}

export interface VerificationReport {
  overall_verdict: VerdictStatus;
  confidence_note: string;
  claims: FactClaimResult[];
  missing_context: string;
}

export interface LibraryCard {
  id: string;
  call_number: string;
  created_at: string;
  mode: CardMode;
  source_type: SourceType;
  research_depth?: ResearchDepth;
  source_label: string;
  title: string;
  tags: string[];
  summary: string;
  explanation_sections?: ExplanationSections;
  verification_report?: VerificationReport;
  citations: SourceCitation[];
  audio_url?: string;
}

export interface HealthResponse {
  status: "ok";
  library_count: number;
  services: { nebius: boolean; tavily: boolean; elevenlabs: boolean };
}

export interface FollowupRequest {
  question: string;
  mode: CardMode;
  context_card_id?: string;
  research_depth?: ResearchDepth;
}

export type FollowupResponse = JobCreated | { decision: "clarify" | "new_book" };

export interface JobCreated {
  job_id: string;
}

export interface LibraryCardDetail {
  card: LibraryCard;
  related_ids: string[];
}

export interface NarrateResponse {
  audio_url: string;
}

export interface TranscribeResponse {
  transcript: string;
}

export interface ApiErrorBody {
  detail: string;
}

export interface StepEvent {
  index: number;
  total: number;
  key: string;
  label: string;
}

export type JobEvent =
  | { type: "step"; data: StepEvent }
  | { type: "done"; data: { card: LibraryCard; reused?: boolean } }
  | { type: "error"; data: { message: string } };

export type IntakeRequest =
  | {
      kind: "json";
      mode: CardMode;
      research_depth?: ResearchDepth;
      source_type: "text" | "url" | "youtube" | "voice";
      content: string;
      /** Optional question or context (links, YouTube and documents). */
      note?: string;
    }
  | { kind: "file"; mode: CardMode; file: File; note?: string; research_depth?: ResearchDepth };

export interface LibraryFilters {
  mode: CardMode | "all";
  source: SourceType | "all";
  q: string;
}
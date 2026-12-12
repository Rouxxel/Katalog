"""Pydantic models for library cards. Mirrors the API contract (snake_case on the wire)."""

from typing import Literal

from pydantic import BaseModel, Field

CardMode = Literal["explain", "verify"]
ResearchDepth = Literal["standard", "scholarly"]
EvidenceLevel = Literal["abstract", "web_excerpt"]
SourceType = Literal["text", "url", "pdf", "docx", "youtube", "voice", "image"]
VerdictStatus = Literal["VERIFIED", "MOSTLY_ACCURATE", "DISPUTED", "MISLEADING", "UNVERIFIED"]

NOTE_MAX_LENGTH = 1000


def clean_note(value: str | None) -> str | None:
    """Trim an optional user note. Empty or whitespace-only becomes ``None``."""
    text = (value or "").strip()
    return text or None


class SourceCitation(BaseModel):
    id: int
    title: str
    url: str
    domain: str
    snippet: str
    doi: str | None = None
    publication_year: int | None = None
    publication_type: str | None = None
    venue: str | None = None
    evidence_level: EvidenceLevel | None = None


class FactClaimResult(BaseModel):
    claim: str
    verdict: VerdictStatus
    explanation: str
    citation_ids: list[int] = Field(default_factory=list)


class ExplanationSections(BaseModel):
    mental_model: str
    deep_dive: str
    nuances_and_misconceptions: str
    curiosity_prompt: str


class VerificationReport(BaseModel):
    overall_verdict: VerdictStatus
    confidence_note: str
    claims: list[FactClaimResult] = Field(default_factory=list)
    missing_context: str


class LibraryCardDraft(BaseModel):
    """A card before it is stored: no id, call number or creation time yet."""

    mode: CardMode
    research_depth: ResearchDepth = "standard"
    source_type: SourceType
    source_label: str
    title: str
    tags: list[str] = Field(default_factory=list)
    summary: str
    explanation_sections: ExplanationSections | None = None
    verification_report: VerificationReport | None = None
    citations: list[SourceCitation] = Field(default_factory=list)
    audio_url: str | None = None


class LibraryCard(LibraryCardDraft):
    id: str
    call_number: str
    created_at: str

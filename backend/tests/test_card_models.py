import pytest
from pydantic import ValidationError

from src.models.card_models import (
    NOTE_MAX_LENGTH,
    FactClaimResult,
    LibraryCard,
    LibraryCardDraft,
    SourceCitation,
    clean_note,
)

CITATION = {
    "id": 1,
    "title": "Example source",
    "url": "https://example.org/a",
    "domain": "example.org",
    "snippet": "A short snippet.",
}

BASE = {
    "id": "6f1c7e0a-0000-4000-8000-000000000001",
    "call_number": "KAT-001",
    "created_at": "2025-01-01T00:00:00Z",
    "source_type": "text",
    "source_label": "Pasted text",
    "title": "A title",
    "tags": ["history", "science"],
    "summary": "Two sentences. Here they are.",
    "citations": [CITATION],
}


def verify_card() -> dict:
    return {
        **BASE,
        "mode": "verify",
        "verification_report": {
            "overall_verdict": "MOSTLY_ACCURATE",
            "confidence_note": "Moderate confidence.",
            "claims": [
                {
                    "claim": "The sky is blue.",
                    "verdict": "VERIFIED",
                    "explanation": "Rayleigh scattering.",
                    "citation_ids": [1],
                }
            ],
            "missing_context": "None.",
        },
    }


def explain_card() -> dict:
    return {
        **BASE,
        "mode": "explain",
        "explanation_sections": {
            "mental_model": "m",
            "deep_dive": "d",
            "nuances_and_misconceptions": "n",
            "curiosity_prompt": "c",
        },
        "audio_url": "/static/audio/abc.mp3",
    }


def test_valid_verify_card_parses():
    card = LibraryCard.model_validate(verify_card())

    assert card.mode == "verify"
    assert card.verification_report.overall_verdict == "MOSTLY_ACCURATE"
    assert card.verification_report.claims[0].citation_ids == [1]
    assert card.explanation_sections is None


def test_valid_explain_card_parses():
    card = LibraryCard.model_validate(explain_card())

    assert card.mode == "explain"
    assert card.explanation_sections.mental_model == "m"
    assert card.audio_url == "/static/audio/abc.mp3"
    assert card.verification_report is None


def test_unknown_verdict_raises():
    data = verify_card()
    data["verification_report"]["overall_verdict"] = "PROBABLY_TRUE"

    with pytest.raises(ValidationError):
        LibraryCard.model_validate(data)


def test_unknown_claim_verdict_raises():
    with pytest.raises(ValidationError):
        FactClaimResult(claim="c", verdict="MAYBE", explanation="e", citation_ids=[])


def test_unknown_mode_and_source_type_raise():
    with pytest.raises(ValidationError):
        LibraryCard.model_validate({**explain_card(), "mode": "summarize"})
    with pytest.raises(ValidationError):
        LibraryCard.model_validate({**explain_card(), "source_type": "video"})


def test_docx_source_type_is_accepted():
    assert LibraryCard.model_validate({**explain_card(), "source_type": "docx"}).source_type == "docx"


def test_draft_has_no_id_call_number_or_created_at():
    draft_fields = set(LibraryCardDraft.model_fields)

    assert not draft_fields & {"id", "call_number", "created_at"}
    assert {"id", "call_number", "created_at"} <= set(LibraryCard.model_fields)


def test_draft_parses_without_stored_fields():
    data = {k: v for k, v in explain_card().items() if k not in {"id", "call_number", "created_at"}}

    assert LibraryCardDraft.model_validate(data).title == "A title"


def test_citation_requires_all_fields():
    with pytest.raises(ValidationError):
        SourceCitation.model_validate({"id": 1, "title": "t"})


def test_clean_note_trims_and_drops_empty():
    assert clean_note("  why is it so?  ") == "why is it so?"
    assert clean_note("   \n") is None
    assert clean_note("") is None
    assert clean_note(None) is None


def test_note_max_length_is_1000():
    assert NOTE_MAX_LENGTH == 1000

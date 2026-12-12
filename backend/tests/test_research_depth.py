"""Exercise scholarly research with fixture abstracts and an isolated model."""

from unittest.mock import AsyncMock

import pytest

from src.resources.clients import nebius_client, openalex_client, tavily_client
from src.resources.errors import UpstreamError
from src.resources.extractors import ExtractedSource
from src.resources.pipelines import explain_pipeline, library_context, prompts, scholarly_evidence, verify_pipeline

SOURCE = ExtractedSource(text="Shading affects solar panels.", label="Pasted text", source_type="text")


def paper(doi, **overrides):
    return {
        "title": "Effects of shading on solar modules",
        "url": f"https://doi.org/{doi}",
        "snippet": "This study measures lower output under partial shading.",
        "doi": doi,
        "publication_year": 2022,
        "publication_type": "preprint",
        "venue": "Example archive",
        "evidence_level": "abstract",
        **overrides,
    }


@pytest.fixture(autouse=True)
def exclude_web_sources(monkeypatch):
    denied = AsyncMock(side_effect=AssertionError("Scholarly evidence must come from OpenAlex"))
    monkeypatch.setattr(tavily_client, "search", denied)
    monkeypatch.setattr(library_context, "collect", denied)
    yield
    denied.assert_not_awaited()


async def test_scholarly_explain_preserves_reference_metadata_and_limits(monkeypatch):
    abstract = paper("10.1000/aa")
    provider_search = AsyncMock(side_effect=[
        [abstract, paper("10.1000/bb", snippet=""), paper("10.1000/cc", evidence_level="web_excerpt")],
        [paper("10.1000/aa", url="https://example.org/alternative"), paper("10.1000/dd")],
    ])
    monkeypatch.setattr(openalex_client, "search", provider_search)
    model = AsyncMock(side_effect=[
        {"topic": "Partial shading", "search_queries": ["shading solar modules", "photovoltaic partial shading"]},
        {"title": "Partial shading", "summary": "The abstract reports lower output [1]. Extra [99]"},
    ])
    monkeypatch.setattr(nebius_client, "chat_json", model)

    draft = await explain_pipeline.run(SOURCE, lambda _: None, research_depth="scholarly")

    assert [call.args[0] for call in provider_search.await_args_list] == [
        "shading solar modules", "photovoltaic partial shading",
    ]
    assert draft.research_depth == "scholarly"
    assert [(cite.id, cite.doi) for cite in draft.citations] == [(1, "10.1000/aa"), (2, "10.1000/dd")]
    assert draft.citations[0].publication_year == 2022 and draft.citations[0].venue == "Example archive"
    assert draft.citations[0].evidence_level == "abstract"
    assert "[1]" in draft.summary and "[99]" not in draft.summary
    system, user, _, _ = model.await_args.args
    assert "peer review" in system and "preprint" in system
    assert "Evidence: abstract (preprint, Example archive, 2022)" in user


@pytest.mark.parametrize("provider_records", [[], [paper("10.1000/aa")]])
async def test_scholarly_explain_errors_when_no_abstract_can_be_cited(monkeypatch, provider_records):
    monkeypatch.setattr(openalex_client, "search", AsyncMock(return_value=provider_records))
    monkeypatch.setattr(nebius_client, "chat_json", AsyncMock(side_effect=[
        {"topic": "Solar modules"},
        {"title": "Solar modules", "summary": "No abstract was cited [99]."},
    ]))
    with pytest.raises(UpstreamError, match=scholarly_evidence.INSUFFICIENT):
        await explain_pipeline.run(SOURCE, lambda _: None, research_depth="scholarly")


def judgment(claims, evidence_ids):
    return {
        "title": "Solar module facts",
        "summary": "All claims were true.",
        "verification_report": {
            "overall_verdict": "VERIFIED",
            "confidence_note": "All claims were true.",
            "missing_context": "",
            "claims": [
                {"claim": claim, "verdict": "VERIFIED", "explanation": "Confirmed.", "citation_ids": ids}
                for claim, ids in zip(claims, evidence_ids, strict=True)
            ],
        },
    }


@pytest.mark.parametrize("first_has_evidence", [False, True])
async def test_scholarly_verification_enforces_per_claim_abstract_support(monkeypatch, first_has_evidence):
    claims = ["Partial shade reduces output.", "The modules store power.", "Output increases in the dark."]
    model = AsyncMock(side_effect=[{"claims": claims}, judgment(claims, [[1], [1, 99], [1]])])
    monkeypatch.setattr(nebius_client, "chat_json", model)
    monkeypatch.setattr(openalex_client, "search", AsyncMock(side_effect=[
        [paper("10.1000/aa")] if first_has_evidence else [],
        [paper("10.1000/bb", evidence_level="web_excerpt")],
        [paper("10.1000/cc", url="http://127.0.0.1/abstract"), paper("10.1000/dd", snippet="")],
    ]))

    draft = await verify_pipeline.run(SOURCE, research_depth="scholarly")

    assert draft.research_depth == "scholarly"
    report = draft.verification_report
    assert report.overall_verdict == "UNVERIFIED"
    assert [claim.claim for claim in report.claims] == claims
    assert [claim.verdict for claim in report.claims] == [
        "VERIFIED" if first_has_evidence else "UNVERIFIED", "UNVERIFIED", "UNVERIFIED",
    ]
    assert [claim.citation_ids for claim in report.claims] == [[1] if first_has_evidence else [], [], []]
    assert all(citation.evidence_level == "abstract" for citation in draft.citations)
    assert "All claims were true." not in draft.summary
    system, user, name, _ = model.await_args.args
    assert name == prompts.JUDGMENT_SCHEMA_NAME and "scholarly abstracts" in system
    assert "Available citation IDs: []" in user


async def test_scholarly_verification_can_use_a_matching_abstract(monkeypatch):
    claim = "Partial shade reduces output."
    monkeypatch.setattr(nebius_client, "chat_json", AsyncMock(side_effect=[
        {"claims": [claim]}, judgment([claim], [[1]]),
    ]))
    monkeypatch.setattr(openalex_client, "search", AsyncMock(return_value=[paper("10.1000/aa")]))

    draft = await verify_pipeline.run(SOURCE, research_depth="scholarly")

    assert draft.verification_report.overall_verdict == "VERIFIED"
    assert draft.verification_report.claims[0].citation_ids == [1]
    assert draft.citations[0].doi == "10.1000/aa"

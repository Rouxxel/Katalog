"""Verify pipeline: extract claims, search for evidence, judge, and enforce the citation rule."""

import asyncio
import inspect
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

from pydantic import ValidationError

from src.models.card_models import FactClaimResult, LibraryCardDraft, SourceCitation, VerificationReport
from src.resources.clients import nebius_client, tavily_client
from src.resources.errors import UpstreamError
from src.resources.extractors import ExtractedSource
from src.resources.pipelines import library_context, prompts, verdict_guard

MAX_CLAIMS = 5
MAX_RESULTS_PER_CLAIM = 5
_SERVICE = "nebius"


async def _report(report_step: Callable[[str], Any] | None, step: str) -> None:
    """Call ``report_step`` with a step key, awaiting the result when the callable is async."""
    if report_step is None:
        return
    result = report_step(step)
    if inspect.isawaitable(result):
        await result


def _clean_claims(raw: Any) -> list[str]:
    """Keep non-empty string claims and cap them at ``MAX_CLAIMS``."""
    if not isinstance(raw, list):
        return []
    claims = [item.strip() for item in raw if isinstance(item, str) and item.strip()]
    return claims[:MAX_CLAIMS]


def _build_citations(results_per_claim: list[list[dict]]) -> list[SourceCitation]:
    """Merge search results into one list, de-duplicated by URL and numbered from 1."""
    citations: list[SourceCitation] = []
    seen: set[str] = set()
    for results in results_per_claim:
        for item in results:
            url = str(item.get("url") or "").strip()
            if not url or url in seen:
                continue
            seen.add(url)
            domain = str(item.get("domain") or "") or (urlparse(url).hostname or "").removeprefix("www.")
            citations.append(
                SourceCitation(
                    id=len(citations) + 1,
                    title=str(item.get("title") or ""),
                    url=url,
                    domain=domain,
                    snippet=str(item.get("snippet") or ""),
                )
            )
    return citations


def _parse_judgment(judgment: dict) -> tuple[str, list[str], str, VerificationReport]:
    try:
        report = VerificationReport.model_validate(judgment.get("verification_report"))
    except ValidationError:
        raise UpstreamError(_SERVICE, "model returned an invalid verification report") from None
    title = str(judgment.get("title") or "").strip()
    tags = [str(tag) for tag in judgment.get("tags") or [] if isinstance(tag, str)]
    summary = str(judgment.get("summary") or "").strip()
    return title, tags, summary, report


async def run(
    source: ExtractedSource, report_step: Callable[[str], Any] | None = None, note: str = ""
) -> LibraryCardDraft:
    """Fact-check ``source`` and return a verify-mode card draft.

    ``report_step`` may be a sync or async callable. It receives ``extracting_claims``,
    ``consulting_archives`` and ``weighing_evidence`` in that order.
    ``note`` is the user's optional question or context, passed to the prompts as untrusted text.
    Raises ``UpstreamError`` when no checkable claims are found or a service call fails.
    """
    await _report(report_step, "extracting_claims")
    system, user, schema_name, schema = prompts.build_verify_claims_prompt(source.text, note)
    extracted = await nebius_client.chat_json(system, user, schema_name, schema)
    claims = _clean_claims(extracted.get("claims"))
    if not claims:
        raise UpstreamError(_SERVICE, "No checkable claims found")

    await _report(report_step, "consulting_archives")
    results_per_claim = await asyncio.gather(
        *(tavily_client.search(claim, max_results=MAX_RESULTS_PER_CLAIM) for claim in claims)
    )
    web_results = list(results_per_claim)
    citations = _build_citations(web_results)
    if citations:
        # Sources cited by related library cards follow the web results; the search above always runs.
        library_results = await library_context.collect(claims)
        citations = _build_citations([*web_results, library_results])

    await _report(report_step, "weighing_evidence")
    system, user, schema_name, schema = prompts.build_verify_judgment_prompt(source.text, claims, citations, note)
    judgment = await nebius_client.chat_json(system, user, schema_name, schema)
    title, tags, summary, report = _parse_judgment(judgment)
    if not citations:
        report = report.model_copy(
            update={
                "claims": [
                    FactClaimResult(
                        claim=claim,
                        verdict="UNVERIFIED",
                        explanation="No sources were found for this claim.",
                        citation_ids=[],
                    )
                    for claim in claims
                ]
            }
        )
    report = verdict_guard.apply(report, citations)

    return LibraryCardDraft(
        mode="verify",
        source_type=source.source_type,
        source_label=source.label,
        title=title or source.label,
        tags=tags,
        summary=summary,
        verification_report=report,
        citations=citations,
    )

"""Verify pipeline: extract claims, search for evidence, judge, and enforce the citation rule."""

import asyncio
import inspect
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError

from src.models.card_models import FactClaimResult, LibraryCardDraft, ResearchDepth, VerificationReport
from src.resources.clients import nebius_client, tavily_client
from src.resources.errors import UpstreamError
from src.resources.extractors import ExtractedSource
from src.resources.pipelines import library_context, prompts, publication, scholarly_evidence, verdict_guard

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


def _parse_judgment(judgment: dict) -> tuple[str, list[str], str, VerificationReport]:
    try:
        report = VerificationReport.model_validate(judgment.get("verification_report"))
    except ValidationError:
        raise UpstreamError(_SERVICE, "model returned an invalid verification report") from None
    title = str(judgment.get("title") or "").strip()
    tags = [str(tag) for tag in judgment.get("tags") or [] if isinstance(tag, str)]
    summary = str(judgment.get("summary") or "").strip()
    return title, tags, summary, report


def _guard_scholarly_claims(
    report: VerificationReport, claims: list[str], allowed_ids: list[set[int]]
) -> VerificationReport:
    judged = {claim.claim.strip(): claim for claim in report.claims}
    guarded = []
    for claim, allowed in zip(claims, allowed_ids, strict=True):
        result = judged.get(claim)
        ids = [number for number in result.citation_ids if number in allowed] if result else []
        if result and ids:
            guarded.append(result.model_copy(update={"citation_ids": ids}))
        else:
            guarded.append(FactClaimResult(
                claim=claim,
                verdict="UNVERIFIED",
                explanation="There was insufficient cited evidence from scholarly abstracts for this claim.",
            ))
    overall = report.overall_verdict
    if overall == "VERIFIED" and any(claim.verdict == "UNVERIFIED" for claim in guarded):
        overall = "UNVERIFIED"
    return report.model_copy(update={"claims": guarded, "overall_verdict": overall})


async def run(
    source: ExtractedSource,
    report_step: Callable[[str], Any] | None = None,
    note: str = "",
    *,
    research_depth: ResearchDepth = "standard",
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
    scholarly_ids = None
    if research_depth == "scholarly":
        citations, scholarly_ids = await scholarly_evidence.search(claims, MAX_RESULTS_PER_CLAIM)
    else:
        results_per_claim = await asyncio.gather(
            *(tavily_client.search(claim, max_results=MAX_RESULTS_PER_CLAIM) for claim in claims)
        )
        citations = publication.collect_citations(results_per_claim)
        if citations:
            # Sources cited by related library cards follow the web results; the search above always runs.
            library_results = await library_context.collect(claims)
            citations = publication.collect_citations([library_results], existing=citations)

    await _report(report_step, "weighing_evidence")
    system, user, schema_name, schema = prompts.build_verify_judgment_prompt(
        source.text, claims, citations, note, scholarly_ids=scholarly_ids
    )
    judgment = await nebius_client.chat_json(system, user, schema_name, schema)
    title, tags, summary, report = _parse_judgment(judgment)
    if scholarly_ids is not None:
        report = _guard_scholarly_claims(report, claims, scholarly_ids)
    elif not citations:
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
    if scholarly_ids is not None:
        if all(claim.verdict == "UNVERIFIED" for claim in report.claims):
            summary = "The available scholarly abstracts did not provide enough evidence to verify these claims."
        elif any(claim.verdict == "UNVERIFIED" for claim in report.claims):
            summary = "The scholarly abstracts supported a verdict for some claims. Other claims remain unverified."
        if any(claim.verdict == "UNVERIFIED" for claim in report.claims):
            report = report.model_copy(update={
                "confidence_note": summary,
                "missing_context": "More detailed findings could help assess the unverified claims.",
            })

    return LibraryCardDraft(
        mode="verify",
        research_depth=research_depth,
        source_type=source.source_type,
        source_label=source.label,
        title=title or source.label,
        tags=tags,
        summary=summary,
        verification_report=report,
        citations=citations,
    )

"""Explain pipeline: turn an extracted source into a cited explanation card draft."""

import asyncio
import inspect
import re
from collections.abc import Awaitable, Callable
from typing import Any

from src.models.card_models import ExplanationSections, LibraryCardDraft, ResearchDepth
from src.resources.clients import nebius_client, tavily_client
from src.resources.errors import UpstreamError
from src.resources.extractors import ExtractedSource
from src.resources.pipelines import library_context, prompts, publication, scholarly_evidence

MAX_QUERIES = 3
MAX_RESULTS_PER_QUERY = 5
MIN_TAGS = 2
MAX_TAGS = 6

_CITATION_MARKER = re.compile(r"\s?\[(\d+)\]")

ReportStep = Callable[[str], Awaitable[None] | None]


async def _report(report_step: ReportStep, step: str) -> None:
    """Call report_step, awaiting the result when it is a coroutine function."""
    result = report_step(step)
    if inspect.isawaitable(result):
        await result


def _clean_queries(raw: Any, topic: str) -> list[str]:
    queries: list[str] = []
    if isinstance(raw, list):
        for item in raw:
            text = str(item).strip()
            if text and text not in queries:
                queries.append(text)
    if not queries and topic:
        queries.append(topic)
    return queries[:MAX_QUERIES]


def _strip_unknown_markers(text: str, valid_ids: set[int]) -> str:
    """Remove [n] markers whose number is not a citation id."""

    def replace(match: re.Match[str]) -> str:
        return match.group(0) if int(match.group(1)) in valid_ids else ""

    return _CITATION_MARKER.sub(replace, text).strip()


def _clean_tags(raw: Any, topic: str) -> list[str]:
    tags: list[str] = []
    if isinstance(raw, list):
        for item in raw:
            tag = str(item).strip().lower()
            if tag and tag not in tags:
                tags.append(tag)
    tags = tags[:MAX_TAGS]
    fallback = [topic.strip().lower(), "explainer"]
    for tag in fallback:
        if len(tags) >= MIN_TAGS:
            break
        if tag and tag not in tags:
            tags.append(tag)
    return tags


def _capitalize_first(text: str) -> str:
    """Upper-case the first letter and leave the rest of the casing as the model wrote it."""
    stripped = text.lstrip()
    return stripped[:1].upper() + stripped[1:]


async def run(
    source: ExtractedSource, report_step: ReportStep, note: str = "", *, research_depth: ResearchDepth = "standard"
) -> LibraryCardDraft:
    """Build an explain-mode card draft for ``source``.

    Reports ``consulting_archives`` after the topic is extracted and ``drafting_specimen`` just
    before the synthesis call. ``note`` is the user's optional question or context, passed to both prompts
    as untrusted text. Raises ``UpstreamError`` when search finds nothing or a service fails.
    """
    scholarly = research_depth == "scholarly"
    system, user, name, schema = prompts.build_explain_topic_prompt(source.text, note, scholarly=scholarly)
    topic_data = await nebius_client.chat_json(system, user, name, schema)
    topic = str(topic_data.get("topic", "")).strip()
    queries = _clean_queries(topic_data.get("search_queries"), topic)

    await _report(report_step, "consulting_archives")

    if scholarly:
        citations, _ = await scholarly_evidence.search(queries, MAX_RESULTS_PER_QUERY)
        if not citations:
            raise UpstreamError("openalex", scholarly_evidence.INSUFFICIENT)
    else:
        result_lists = await asyncio.gather(
            *(tavily_client.search(query, max_results=MAX_RESULTS_PER_QUERY) for query in queries)
        )
        citations = publication.collect_citations(result_lists)
        if not citations:
            raise UpstreamError("tavily", "No sources found")
        # Sources cited by related library cards follow the web results; the search above always runs.
        library_results = await library_context.collect([topic])
        citations = publication.collect_citations([library_results], existing=citations)

    await _report(report_step, "drafting_specimen")

    system, user, name, schema = prompts.build_explain_synthesis_prompt(
        source.text, topic, citations, note, scholarly=scholarly
    )
    draft = await nebius_client.chat_json(system, user, name, schema)

    valid_ids = {citation.id for citation in citations}
    raw_sections = draft.get("explanation_sections") or {}
    sections = ExplanationSections(
        **{
            field: _strip_unknown_markers(str(raw_sections.get(field, "")), valid_ids)
            for field in ExplanationSections.model_fields
        }
    )
    summary = _strip_unknown_markers(str(draft.get("summary", "")), valid_ids)
    if scholarly and not any(_CITATION_MARKER.search(text) for text in (summary, *sections.model_dump().values())):
        raise UpstreamError("openalex", scholarly_evidence.INSUFFICIENT)
    return LibraryCardDraft(
        mode="explain",
        research_depth=research_depth,
        source_type=source.source_type,
        source_label=source.label,
        title=_capitalize_first(_strip_unknown_markers(str(draft.get("title", "")), valid_ids)),
        tags=_clean_tags(draft.get("tags"), topic),
        summary=summary,
        explanation_sections=sections,
        citations=citations,
    )

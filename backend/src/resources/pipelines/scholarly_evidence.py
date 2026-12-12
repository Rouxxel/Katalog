"""Collect publishable academic abstracts and keep the evidence retrieved for each query."""

import asyncio

from src.models.card_models import SourceCitation
from src.resources.clients import openalex_client
from src.resources.pipelines import publication

INSUFFICIENT = "OpenAlex did not provide enough scholarly evidence. Refine your topic or choose Standard."


async def search(queries: list[str], max_results: int) -> tuple[list[SourceCitation], list[set[int]]]:
    result_lists = await asyncio.gather(*(openalex_client.search(query, max_results=max_results) for query in queries))
    citations: list[SourceCitation] = []
    query_ids: list[set[int]] = []
    by_url: dict[str, int] = {}
    by_doi: dict[str, int] = {}
    for results in result_lists:
        abstracts = [
            item for item in results
            if item.get("evidence_level") == "abstract" and (item.get("snippet") or "").strip()
        ]
        ids = set()
        for citation in publication.collect_citations([abstracts]):
            identifier = by_url.get(citation.url) or by_doi.get(citation.doi or "")
            if identifier is None:
                identifier = len(citations) + 1
                citations.append(citation.model_copy(update={"id": identifier}))
            by_url[citation.url] = identifier
            if citation.doi:
                by_doi[citation.doi] = identifier
            ids.add(identifier)
        query_ids.append(ids)
    return citations, query_ids

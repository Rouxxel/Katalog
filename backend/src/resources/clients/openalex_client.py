"""Retrieve abstract-level scholarly evidence from OpenAlex Works."""

import math
import os
import re
from urllib.parse import quote, unquote, urlsplit, urlunsplit

import httpx
from dotenv import load_dotenv

from src.resources.errors import UpstreamError
from src.resources.pipelines.publication import public_url
from src.utils.custom_logger import format_fields, log_handler

load_dotenv()

_WORKS_URL = "https://api.openalex.org/works"
_FIELDS = (
    "id,doi,title,publication_year,type,is_retracted,is_pulled,"
    "abstract_inverted_index,primary_location,relevance_score"
)
_MAX_QUERY_CHARS = 500
_MAX_CANDIDATES = 50
_MAX_ABSTRACT_WORDS = 300
_MAX_ABSTRACT_CHARS = 1_500
_PUBLISHED_TYPES = {"article", "review", "book", "book-chapter", "proceedings-article"}
_WITHDRAWN_TITLE = re.compile(r"^(?:\[\s*)?(?:withdrawn|retracted|withdrawal|retraction)(?:\s*[:—–\]\-]|$)", re.I)


def _failure(message: str, reason: str, status: int | None = None) -> UpstreamError:
    log_handler.warning(
        "upstream_failure "
        + format_fields(service="openalex", action="search", outcome="gave_up", error=reason, status=status)
    )
    return UpstreamError("openalex", message)


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _mapping(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _abstract(index: object) -> str:
    words = [""] * _MAX_ABSTRACT_WORDS
    for word, positions in _mapping(index).items():
        if not isinstance(word, str) or not word.strip() or not isinstance(positions, list):
            continue
        for position in positions:
            if type(position) is int and 0 <= position < len(words):
                words[position] = word.strip()[: _MAX_ABSTRACT_CHARS + 1]

    # Keep the contiguous excerpt so a malformed index cannot join unrelated text.
    if "" in words:
        words = words[: words.index("")]
    snippet = " ".join(words)
    if len(snippet) > _MAX_ABSTRACT_CHARS:
        prefix = snippet[: _MAX_ABSTRACT_CHARS + 1]
        snippet = prefix.rsplit(" ", 1)[0] if " " in prefix else ""
    return snippet


def _doi(value: object) -> str:
    doi = unquote(_text(value)).lower()
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", doi)
    return doi if re.fullmatch(r"10\.\d{4,}/[^\s\\\x00-\x1f\x7f]+", doi) else ""


def _https_url(value: object) -> str:
    try:
        url = urlsplit(public_url(_text(value)))
        netloc = url.netloc
        if url.port == (80 if url.scheme == "http" else 443):
            netloc = netloc.rsplit(":", 1)[0]
    except ValueError:
        return ""
    return urlunsplit(("https", netloc, url.path or "/", url.query, ""))


def _candidate(work: dict) -> tuple[dict, set[str]] | None:
    title = _text(work.get("title"))
    if work.get("is_retracted") or work.get("is_pulled") or not title or _WITHDRAWN_TITLE.match(title):
        return None

    snippet = _abstract(work.get("abstract_inverted_index"))
    if not any(character.isalnum() for character in snippet):
        return None

    location = _mapping(work.get("primary_location"))
    landing_page = _https_url(location.get("landing_page_url"))
    doi = _doi(work.get("doi")) or _doi(landing_page)
    doi_url = _https_url("https://doi.org/" + quote(doi, safe="/")) if doi else ""
    url = doi_url or landing_page or _https_url(work.get("id"))
    if not url:
        return None

    item = {
        "url": url,
        "title": title,
        "domain": urlsplit(url).hostname.removeprefix("www."),
        "snippet": snippet,
        "evidence_level": "abstract",
    }
    if doi_url:
        item["doi"] = doi
    year = work.get("publication_year")
    if type(year) is int:
        item["publication_year"] = year
    publication_type = _text(work.get("type"))
    if publication_type:
        item["publication_type"] = publication_type
    venue = _text(_mapping(location.get("source")).get("display_name"))
    if venue:
        item["venue"] = venue
    identities = {url}
    if landing_page:
        identities.add(landing_page)
    return item, identities


def _rank(work: dict) -> tuple[float, bool]:
    score = work.get("relevance_score")
    has_score = type(score) is int or (type(score) is float and math.isfinite(score))
    relevance = score if has_score else -math.inf
    return relevance, _text(work.get("type")) in _PUBLISHED_TYPES


async def search(query: str, max_results: int = 5) -> list[dict]:
    """Search Works for abstract excerpts in relevance order.

    An empty list means there were no usable hits. Provider failures raise a sanitized UpstreamError.
    """
    query = query.strip()[:_MAX_QUERY_CHARS]
    limit = min(max_results, _MAX_CANDIDATES)
    if not query or limit <= 0:
        return []

    api_key = os.getenv("OPENALEX_API_KEY", "").strip()
    if not api_key:
        raise _failure("Set OPENALEX_API_KEY to enable scholarly search.", "MissingConfig")

    page_size = min(_MAX_CANDIDATES, max(10, limit * 3))
    failure = None
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(
                _WORKS_URL,
                params={"search": query, "select": _FIELDS, "per_page": page_size},
                headers={"Authorization": f"Bearer {api_key}"},
            )
            response.raise_for_status()
            works = _mapping(response.json()).get("results")
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        message = "OpenAlex scholarly search is temporarily unavailable."
        if status in (401, 403):
            message = "OpenAlex rejected the credentials. Check OPENALEX_API_KEY."
        failure = _failure(message, "HTTPStatusError", status)
    except (httpx.HTTPError, ValueError):
        failure = _failure("OpenAlex scholarly search is temporarily unavailable.", "RequestError")
    if failure is not None:
        raise failure
    if not isinstance(works, list):
        raise _failure("OpenAlex returned an invalid scholarly search response.", "InvalidResponse")

    results = []
    seen = set()
    for work in sorted(filter(lambda item: isinstance(item, dict), works[:page_size]), key=_rank, reverse=True):
        candidate = _candidate(work)
        if candidate is None:
            continue
        item, identities = candidate
        duplicate = not seen.isdisjoint(identities)
        seen.update(identities)
        if duplicate:
            continue
        results.append(item)
        if len(results) == limit:
            break
    return results

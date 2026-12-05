"""Tavily client for web search and URL extraction."""

import logging
import os
from urllib.parse import urlparse

from dotenv import load_dotenv
from tavily import AsyncTavilyClient
from tavily.errors import InvalidAPIKeyError, MissingAPIKeyError

from src.resources.errors import UpstreamError
from src.utils.custom_logger import format_fields, log_handler

load_dotenv()

SERVICE_NAME = "tavily"


def _fail(action: str, message: str, cause_type: str, level: int = logging.ERROR) -> UpstreamError:
    """Log the failure once and return the error carrying the details the job log line reports."""
    log_handler.log(
        level,
        "upstream_failure " + format_fields(service=SERVICE_NAME, action=action, outcome="gave_up", error=cause_type),
    )
    error = UpstreamError(SERVICE_NAME, message)
    error.cause_type = cause_type
    error.status_code = None
    error.model = None
    return error


def _build_client() -> AsyncTavilyClient:
    api_key = os.getenv("TAVILY_API_KEY", "").strip()
    if not api_key:
        raise _fail("setup", "missing required environment variable TAVILY_API_KEY", "MissingConfig")
    return AsyncTavilyClient(api_key=api_key)


def _failure_message(action: str, exc: Exception) -> str:
    if isinstance(exc, InvalidAPIKeyError | MissingAPIKeyError):
        return "The API key was rejected. Check TAVILY_API_KEY."
    return f"{action} failed ({type(exc).__name__})"


def _domain(url: str) -> str:
    host = urlparse(url).hostname or ""
    return host.removeprefix("www.")


async def search(query: str, max_results: int = 5, include_domains: list[str] | None = None) -> list[dict]:
    """Search the web and return ``{title, url, domain, snippet}`` items.

    ``include_domains`` restricts the results to those domains when given.
    """
    client = _build_client()
    options: dict = {"query": query, "max_results": max_results}
    if include_domains:
        options["include_domains"] = include_domains
    try:
        response = await client.search(**options)
    except Exception as exc:
        raise _fail("search", _failure_message("search", exc), type(exc).__name__) from None

    results = []
    for item in response.get("results", []):
        url = item.get("url", "")
        results.append(
            {
                "title": item.get("title", ""),
                "url": url,
                "domain": _domain(url),
                "snippet": item.get("content", ""),
            }
        )
    return results


async def extract(url: str) -> dict:
    """Fetch a page and return ``{title, text}``."""
    client = _build_client()
    try:
        response = await client.extract(urls=[url])
    except Exception as exc:
        raise _fail("extract", _failure_message("extract", exc), type(exc).__name__) from None

    results = response.get("results", [])
    if not results:
        #The URL extractor falls back to search excerpts for this case, so it is logged as a warning
        raise _fail("extract", "extract returned no content for the url", "NoContent", level=logging.WARNING)
    first = results[0]
    return {"title": first.get("title") or "", "text": first.get("raw_content") or ""}

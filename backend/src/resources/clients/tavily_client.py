"""Tavily client for web search and URL extraction."""

import os
from urllib.parse import urlparse

from dotenv import load_dotenv
from tavily import AsyncTavilyClient

from src.resources.errors import UpstreamError

load_dotenv()

SERVICE_NAME = "tavily"


def _build_client() -> AsyncTavilyClient:
    api_key = os.getenv("TAVILY_API_KEY", "").strip()
    if not api_key:
        raise UpstreamError(SERVICE_NAME, "missing required environment variable TAVILY_API_KEY")
    return AsyncTavilyClient(api_key=api_key)


def _domain(url: str) -> str:
    host = urlparse(url).hostname or ""
    return host.removeprefix("www.")


async def search(query: str, max_results: int = 5) -> list[dict]:
    """Search the web and return ``{title, url, domain, snippet}`` items."""
    client = _build_client()
    try:
        response = await client.search(query=query, max_results=max_results)
    except Exception as exc:
        raise UpstreamError(SERVICE_NAME, f"search failed ({type(exc).__name__})") from None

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
        raise UpstreamError(SERVICE_NAME, f"extract failed ({type(exc).__name__})") from None

    results = response.get("results", [])
    if not results:
        raise UpstreamError(SERVICE_NAME, "extract returned no content for the url")
    first = results[0]
    return {"title": first.get("title") or "", "text": first.get("raw_content") or ""}

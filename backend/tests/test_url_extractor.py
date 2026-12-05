"""Tests for the web article URL extractor (Tavily is mocked)."""

import pytest

from src.resources.errors import ExtractionError, UpstreamError
from src.resources.extractors import MAX_CHARS, TRUNCATION_MARKER, url_extractor


@pytest.fixture
def tavily_calls(monkeypatch):
    calls = []

    async def fake_extract(url):
        calls.append(url)
        return {"title": "A Title", "text": "Some article text."}

    monkeypatch.setattr(url_extractor.tavily_client, "extract", fake_extract)
    return calls


async def test_valid_url_succeeds(tavily_calls):
    result = await url_extractor.extract("https://example.org/post?id=1")
    assert result.text == "Some article text."
    assert result.label == "A Title"
    assert result.source_type == "url"
    assert tavily_calls == ["https://example.org/post?id=1"]


async def test_label_falls_back_to_url(monkeypatch):
    async def fake_extract(url):
        return {"title": "", "text": "body"}

    monkeypatch.setattr(url_extractor.tavily_client, "extract", fake_extract)
    result = await url_extractor.extract("http://example.org/a")
    assert result.label == "http://example.org/a"


@pytest.mark.parametrize(
    "url",
    [
        "ftp://x",
        "http://127.0.0.1",
        "http://localhost",
        "http://app.localhost/x",
        "http://[::1]/x",
        "http://user:pw@host.com",
        "not a url",
        "",
        "https://",
        "http://host.com:notaport/",
    ],
)
async def test_invalid_urls_rejected_before_tavily(url, tavily_calls):
    with pytest.raises(ExtractionError):
        await url_extractor.extract(url)
    assert tavily_calls == []


async def test_empty_text_raises(monkeypatch):
    async def fake_extract(url):
        return {"title": "T", "text": "   "}

    monkeypatch.setattr(url_extractor.tavily_client, "extract", fake_extract)
    with pytest.raises(ExtractionError):
        await url_extractor.extract("https://example.org")


async def test_long_text_truncated(monkeypatch):
    async def fake_extract(url):
        return {"title": "T", "text": "a" * (MAX_CHARS + 500)}

    monkeypatch.setattr(url_extractor.tavily_client, "extract", fake_extract)
    result = await url_extractor.extract("https://example.org")
    assert result.text == "a" * MAX_CHARS + TRUNCATION_MARKER


async def test_upstream_error_propagates(monkeypatch):
    async def fake_extract(url):
        raise UpstreamError("tavily", "extract failed (X)")

    monkeypatch.setattr(url_extractor.tavily_client, "extract", fake_extract)
    with pytest.raises(UpstreamError):
        await url_extractor.extract("https://example.org")


REDDIT_URL = "https://www.reddit.com/r/explainlikeimfive/comments/1s3piv5/eli5_what_is_esotericismesoteric/"


def _no_content_error():
    error = UpstreamError("tavily", "extract returned no content for the url")
    error.cause_type = "NoContent"
    return error


@pytest.fixture
def blocked_page(monkeypatch):
    """Extract finds no content; search returns whatever ``state['results']`` holds."""
    state = {"results": [], "searches": []}

    async def fake_extract(url):
        raise _no_content_error()

    async def fake_search(query, max_results=5, include_domains=None):
        state["searches"].append({"query": query, "include_domains": include_domains})
        return state["results"]

    monkeypatch.setattr(url_extractor.tavily_client, "extract", fake_extract)
    monkeypatch.setattr(url_extractor.tavily_client, "search", fake_search)
    return state


async def test_unreadable_page_falls_back_to_search_excerpt(blocked_page):
    blocked_page["results"] = [
        {
            "title": "Other thread",
            "url": "https://www.reddit.com/r/other/comments/abc/other_thread/",
            "domain": "reddit.com",
            "snippet": "wrong",
        },
        {
            "title": "ELI5: What is esotericism/esoteric?",
            "url": "https://reddit.com/r/explainlikeimfive/comments/1s3piv5/eli5_what_is_esotericismesoteric?ref=x",
            "domain": "reddit.com",
            "snippet": "Esotericism is knowledge meant for a small group.",
        },
    ]

    result = await url_extractor.extract(REDDIT_URL)

    assert result.label == "ELI5: What is esotericism/esoteric? (excerpt)"
    assert "Esotericism is knowledge meant for a small group." in result.text
    assert "ELI5: What is esotericism/esoteric?" in result.text
    assert result.source_type == "url"


async def test_fallback_search_is_restricted_to_the_url_host(blocked_page):
    blocked_page["results"] = []
    with pytest.raises(ExtractionError):
        await url_extractor.extract(REDDIT_URL)

    search = blocked_page["searches"][0]
    assert search["include_domains"] == ["reddit.com"]
    assert "eli5" in search["query"] and "esotericismesoteric" in search["query"]
    assert "1s3piv5" not in search["query"]
    assert "_" not in search["query"] and "/" not in search["query"]


async def test_truncated_slug_still_matches(blocked_page):
    blocked_page["results"] = [
        {
            "title": "Thread",
            "url": "https://www.reddit.com/r/explainlikeimfive/comments/1s3piv5/eli5_what_is_esoter",
            "domain": "reddit.com",
            "snippet": "Short excerpt.",
        }
    ]

    result = await url_extractor.extract(REDDIT_URL)

    assert result.label == "Thread (excerpt)"


async def test_no_matching_result_asks_for_pasted_text(blocked_page):
    blocked_page["results"] = [
        {"title": "Else", "url": "https://www.reddit.com/r/x/comments/9/else/", "domain": "reddit.com", "snippet": "no"}
    ]

    with pytest.raises(ExtractionError) as info:
        await url_extractor.extract(REDDIT_URL)

    assert info.value.message == "This site does not allow automatic reading. Paste the text of the page instead."


async def test_matching_result_without_content_asks_for_pasted_text(blocked_page):
    blocked_page["results"] = [{"title": "T", "url": REDDIT_URL, "domain": "reddit.com", "snippet": "  "}]

    with pytest.raises(ExtractionError, match="Paste the text"):
        await url_extractor.extract(REDDIT_URL)


async def test_other_upstream_errors_do_not_trigger_the_search_fallback(monkeypatch):
    searched = []

    async def fake_extract(url):
        error = UpstreamError("tavily", "extract failed (RuntimeError)")
        error.cause_type = "RuntimeError"
        raise error

    async def fake_search(query, max_results=5, include_domains=None):
        searched.append(query)
        return []

    monkeypatch.setattr(url_extractor.tavily_client, "extract", fake_extract)
    monkeypatch.setattr(url_extractor.tavily_client, "search", fake_search)

    with pytest.raises(UpstreamError):
        await url_extractor.extract(REDDIT_URL)

    assert searched == []


async def test_invalid_url_never_reaches_the_search_fallback(blocked_page):
    with pytest.raises(ExtractionError):
        await url_extractor.extract("http://127.0.0.1/r/x")

    assert blocked_page["searches"] == []

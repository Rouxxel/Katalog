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

"""Tests for the YouTube extractor (transcript library and oEmbed HTTP are mocked)."""

from types import SimpleNamespace

import httpx
import pytest
from youtube_transcript_api import NoTranscriptFound, TranscriptsDisabled

from src.resources.errors import ExtractionError
from src.resources.extractors import MAX_CHARS, TRUNCATION_MARKER, youtube_extractor

VIDEO_ID = "dQw4w9WgXcQ"


class FakeTranscript:
    def __init__(self, texts):
        self.texts = texts

    def fetch(self):
        return [SimpleNamespace(text=text) for text in self.texts]


class FakeTranscriptList:
    def __init__(self, english=None, others=()):
        self.english = english
        self.others = list(others)

    def find_transcript(self, languages):
        if self.english is None:
            raise NoTranscriptFound(VIDEO_ID, languages, self)
        return self.english

    def __iter__(self):
        return iter(self.others)


@pytest.fixture
def transcript_api(monkeypatch):
    """Install a fake transcript API; set ``state['list']`` or ``state['error']`` per test."""
    state = {"list": FakeTranscriptList(FakeTranscript(["hello", "world"])), "error": None, "ids": []}

    class FakeApi:
        def list(self, video_id):
            state["ids"].append(video_id)
            if state["error"] is not None:
                raise state["error"]
            return state["list"]

    monkeypatch.setattr(youtube_extractor, "YouTubeTranscriptApi", FakeApi)
    return state


def _mock_http(monkeypatch, handler):
    real_client = httpx.AsyncClient

    def factory(**kwargs):
        return real_client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(youtube_extractor.httpx, "AsyncClient", factory)


@pytest.fixture
def oembed(monkeypatch):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"title": "  A Fine Video  "})

    _mock_http(monkeypatch, handler)
    return requests


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.youtube.com/watch?v={VIDEO_ID}",
        f"http://youtube.com/watch?v={VIDEO_ID}&t=10s",
        f"https://m.youtube.com/watch?feature=share&v={VIDEO_ID}",
        f"https://youtu.be/{VIDEO_ID}?si=abc",
        f"https://www.youtube.com/shorts/{VIDEO_ID}",
        f"https://www.youtube.com/embed/{VIDEO_ID}",
        f"  https://YOUTU.BE/{VIDEO_ID}  ",
    ],
)
def test_url_forms_yield_the_same_id(url):
    assert youtube_extractor.parse_video_id(url) == VIDEO_ID


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.com/watch?v=abc",
        f"https://evil.com/watch?v={VIDEO_ID}",
        f"https://youtube.com.evil.com/watch?v={VIDEO_ID}",
        f"https://notyoutube.com/watch?v={VIDEO_ID}",
        f"https://user@youtube.com/watch?v={VIDEO_ID}",
        f"ftp://youtube.com/watch?v={VIDEO_ID}",
        "https://www.youtube.com/watch?v=short",
        "https://www.youtube.com/watch",
        "https://www.youtube.com/",
        f"https://www.youtube.com/playlist/{VIDEO_ID}",
        "not a url",
        "",
    ],
)
def test_invalid_urls_are_rejected(url):
    with pytest.raises(ExtractionError):
        youtube_extractor.parse_video_id(url)


@pytest.fixture
def oembed_down(monkeypatch):
    _mock_http(monkeypatch, lambda request: httpx.Response(404))


async def test_extract_returns_transcript_and_title(transcript_api, oembed):
    result = await youtube_extractor.extract(f"https://youtu.be/{VIDEO_ID}")

    assert result.text == "hello world"
    assert result.label == "A Fine Video"
    assert result.source_type == "youtube"
    assert transcript_api["ids"] == [VIDEO_ID]
    assert oembed[0].url.params["format"] == "json"
    assert oembed[0].url.params["url"] == f"https://youtu.be/{VIDEO_ID}"


async def test_non_english_transcript_is_used_when_no_english(transcript_api, oembed):
    transcript_api["list"] = FakeTranscriptList(None, [FakeTranscript(["hola", "mundo"])])

    result = await youtube_extractor.extract(f"https://youtu.be/{VIDEO_ID}")

    assert result.text == "hola mundo"


async def test_rejected_url_never_reaches_the_library(transcript_api, oembed):
    with pytest.raises(ExtractionError):
        await youtube_extractor.extract(f"https://youtube.com.evil.com/watch?v={VIDEO_ID}")

    assert transcript_api["ids"] == []
    assert oembed == []


async def test_transcripts_disabled_raises_extraction_error(transcript_api, oembed_down):
    transcript_api["error"] = TranscriptsDisabled(VIDEO_ID)

    with pytest.raises(ExtractionError, match="No transcript"):
        await youtube_extractor.extract(f"https://youtu.be/{VIDEO_ID}")


async def test_no_transcript_at_all_raises_extraction_error(transcript_api, oembed_down):
    transcript_api["list"] = FakeTranscriptList(None, [])

    with pytest.raises(ExtractionError, match="No transcript"):
        await youtube_extractor.extract(f"https://youtu.be/{VIDEO_ID}")


async def test_empty_transcript_raises_extraction_error(transcript_api, oembed_down):
    transcript_api["list"] = FakeTranscriptList(FakeTranscript(["", "  "]))

    with pytest.raises(ExtractionError, match="No transcript"):
        await youtube_extractor.extract(f"https://youtu.be/{VIDEO_ID}")


async def test_unexpected_library_failure_raises_readable_error(transcript_api, oembed):
    transcript_api["error"] = RuntimeError("boom with internal detail")

    with pytest.raises(ExtractionError) as info:
        await youtube_extractor.extract(f"https://youtu.be/{VIDEO_ID}")

    assert "boom" not in info.value.message


@pytest.mark.parametrize(
    "handler",
    [
        lambda request: httpx.Response(404),
        lambda request: httpx.Response(200, text="not json"),
        lambda request: httpx.Response(200, json={"title": "  "}),
        lambda request: httpx.Response(200, json=["unexpected"]),
        lambda request: (_ for _ in ()).throw(httpx.ConnectTimeout("slow")),
    ],
)
async def test_title_falls_back_when_oembed_fails(transcript_api, monkeypatch, handler):
    _mock_http(monkeypatch, handler)

    result = await youtube_extractor.extract(f"https://youtu.be/{VIDEO_ID}")

    assert result.label == f"YouTube video {VIDEO_ID}"
    assert result.text == "hello world"


async def test_long_transcript_is_truncated(transcript_api, oembed):
    transcript_api["list"] = FakeTranscriptList(FakeTranscript(["word"] * 10000))

    result = await youtube_extractor.extract(f"https://youtu.be/{VIDEO_ID}")

    assert result.text.endswith(TRUNCATION_MARKER)
    assert len(result.text) == MAX_CHARS + len(TRUNCATION_MARKER)


@pytest.mark.parametrize(
    "error",
    [TranscriptsDisabled(VIDEO_ID), None],
    ids=["transcripts_disabled", "empty_transcript"],
)
async def test_video_without_transcript_falls_back_to_title_and_channel(transcript_api, monkeypatch, error):
    if error is not None:
        transcript_api["error"] = error
    else:
        transcript_api["list"] = FakeTranscriptList(FakeTranscript([" "]))
    metadata = {"title": " Esotericism 101 ", "author_name": "Ada"}
    _mock_http(monkeypatch, lambda request: httpx.Response(200, json=metadata))

    result = await youtube_extractor.extract(f"https://youtu.be/{VIDEO_ID}")

    assert result.text == "Video title: Esotericism 101 Channel: Ada"
    assert result.label == "Esotericism 101 (no transcript)"
    assert result.source_type == "youtube"


async def test_title_only_fallback_when_channel_is_missing(transcript_api, monkeypatch):
    transcript_api["list"] = FakeTranscriptList(None, [])
    _mock_http(monkeypatch, lambda request: httpx.Response(200, json={"title": "Just a title"}))

    result = await youtube_extractor.extract(f"https://youtu.be/{VIDEO_ID}")

    assert result.text == "Video title: Just a title"
    assert result.label == "Just a title (no transcript)"


@pytest.mark.parametrize(
    "handler",
    [
        lambda request: httpx.Response(404),
        lambda request: httpx.Response(200, json={"title": "  ", "author_name": "Ada"}),
        lambda request: httpx.Response(200, json=["unexpected"]),
    ],
)
async def test_no_transcript_and_no_title_raises(transcript_api, monkeypatch, handler):
    transcript_api["error"] = TranscriptsDisabled(VIDEO_ID)
    _mock_http(monkeypatch, handler)

    with pytest.raises(ExtractionError, match="No transcript"):
        await youtube_extractor.extract(f"https://youtu.be/{VIDEO_ID}")


async def test_unexpected_failure_does_not_use_the_title_fallback(transcript_api, oembed):
    transcript_api["error"] = RuntimeError("boom")

    with pytest.raises(ExtractionError, match="could not be read"):
        await youtube_extractor.extract(f"https://youtu.be/{VIDEO_ID}")

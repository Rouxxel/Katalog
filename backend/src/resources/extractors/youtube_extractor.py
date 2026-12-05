"""Read the transcript of a YouTube video."""

import asyncio
import re
from urllib.parse import parse_qs, urlparse

import httpx
from youtube_transcript_api import NoTranscriptFound, YouTubeTranscriptApi, YouTubeTranscriptApiException

from src.resources.errors import ExtractionError
from src.resources.extractors import ExtractedSource, truncate

SOURCE_TYPE = "youtube"
OEMBED_URL = "https://www.youtube.com/oembed"
OEMBED_TIMEOUT_SECONDS = 5.0
PREFERRED_LANGUAGES = ["en", "en-US", "en-GB"]

_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com"}
_SHORT_HOST = "youtu.be"
_PATH_PREFIXES = ("shorts", "embed")


def _invalid() -> ExtractionError:
    return ExtractionError("Enter a valid YouTube video link.")


def parse_video_id(url: str) -> str:
    """Return the 11-character video id in a YouTube link, or raise ExtractionError."""
    if not isinstance(url, str) or not url.strip():
        raise _invalid()
    try:
        parsed = urlparse(url.strip())
        host = (parsed.hostname or "").rstrip(".").lower()
        _ = parsed.port
    except ValueError:
        raise _invalid() from None
    if parsed.scheme not in ("http", "https") or parsed.username is not None or parsed.password is not None:
        raise _invalid()

    segments = [part for part in parsed.path.split("/") if part]
    candidate = ""
    if host == _SHORT_HOST:
        candidate = segments[0] if segments else ""
    elif host in _YOUTUBE_HOSTS:
        if parsed.path.rstrip("/") == "/watch":
            candidate = (parse_qs(parsed.query).get("v") or [""])[0]
        elif len(segments) >= 2 and segments[0] in _PATH_PREFIXES:
            candidate = segments[1]
    if not _VIDEO_ID.fullmatch(candidate):
        raise _invalid()
    return candidate


def _fetch_transcript_text(video_id: str) -> str:
    """Blocking: download the transcript, preferring English and accepting auto-generated captions."""
    transcripts = YouTubeTranscriptApi().list(video_id)
    try:
        transcript = transcripts.find_transcript(PREFERRED_LANGUAGES)
    except NoTranscriptFound:
        transcript = next(iter(transcripts), None)
        if transcript is None:
            raise
    fetched = transcript.fetch()
    return " ".join(snippet.text.strip() for snippet in fetched if snippet.text.strip())


async def _fetch_title(url: str, video_id: str) -> str:
    fallback = f"YouTube video {video_id}"
    try:
        async with httpx.AsyncClient(timeout=OEMBED_TIMEOUT_SECONDS) as client:
            response = await client.get(OEMBED_URL, params={"url": url, "format": "json"})
            response.raise_for_status()
            title = response.json().get("title")
    except (httpx.HTTPError, ValueError, AttributeError):
        return fallback
    if isinstance(title, str) and title.strip():
        return title.strip()
    return fallback


async def extract(url: str) -> ExtractedSource:
    """Read the transcript of a YouTube video, labelled with the video title."""
    video_id = parse_video_id(url)
    clean_url = url.strip()
    try:
        text = await asyncio.to_thread(_fetch_transcript_text, video_id)
    except YouTubeTranscriptApiException:
        raise ExtractionError("No transcript is available for this video.") from None
    except Exception:
        raise ExtractionError("The transcript of this video could not be read. Please try again.") from None
    if not text:
        raise ExtractionError("No transcript is available for this video.")
    label = await _fetch_title(clean_url, video_id)
    return ExtractedSource(text=truncate(text), label=label, source_type=SOURCE_TYPE)

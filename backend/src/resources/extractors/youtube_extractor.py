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


async def _fetch_oembed(url: str) -> dict:
    """Return the oEmbed metadata of a video, or an empty dict when it cannot be read."""
    try:
        async with httpx.AsyncClient(timeout=OEMBED_TIMEOUT_SECONDS) as client:
            response = await client.get(OEMBED_URL, params={"url": url, "format": "json"})
            response.raise_for_status()
            data = response.json()
    except (httpx.HTTPError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _clean(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


async def _title_only_source(url: str) -> ExtractedSource:
    """Describe a video that has no transcript by its title and channel, so the topic can still be researched."""
    metadata = await _fetch_oembed(url)
    title = _clean(metadata.get("title"))
    if not title:
        raise ExtractionError("No transcript is available for this video.")
    text = f"Video title: {title}"
    author = _clean(metadata.get("author_name"))
    if author:
        text += f" Channel: {author}"
    return ExtractedSource(text=truncate(text), label=f"{title} (no transcript)", source_type=SOURCE_TYPE)


async def extract(url: str) -> ExtractedSource:
    """Read the transcript of a YouTube video, labelled with the video title.

    A video without a transcript falls back to its title and channel.
    """
    video_id = parse_video_id(url)
    clean_url = url.strip()
    try:
        text = await asyncio.to_thread(_fetch_transcript_text, video_id)
    except YouTubeTranscriptApiException:
        return await _title_only_source(clean_url)
    except Exception:
        raise ExtractionError("The transcript of this video could not be read. Please try again.") from None
    if not text:
        return await _title_only_source(clean_url)
    title = _clean((await _fetch_oembed(clean_url)).get("title")) or f"YouTube video {video_id}"
    return ExtractedSource(text=truncate(text), label=title, source_type=SOURCE_TYPE)

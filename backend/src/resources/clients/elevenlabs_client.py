"""ElevenLabs client for narration (text to speech) and transcription (speech to text).

Uses the ElevenLabs REST API through httpx:
- POST /v1/text-to-speech/{voice_id}  (JSON body ``{text, model_id}``, returns mp3 bytes)
- POST /v1/speech-to-text             (multipart ``file`` and ``model_id``, returns JSON with ``text``)

Configuration comes from the environment, read on every call: ELEVENLABS_API_KEY,
ELEVENLABS_VOICE_ID, ELEVENLABS_TTS_MODEL and ELEVENLABS_STT_MODEL. Secrets and
request or response bodies are never logged or placed in error messages.
"""

import os

import httpx
from dotenv import load_dotenv

from src.resources.errors import UpstreamError
from src.utils.custom_logger import format_fields, log_handler

load_dotenv()

SERVICE_NAME = "elevenlabs"
BASE_URL = "https://api.elevenlabs.io/v1"
DEFAULT_TTS_MODEL = "eleven_multilingual_v2"
DEFAULT_STT_MODEL = "scribe_v1"
REQUEST_TIMEOUT_SECONDS = 60.0


class MissingConfigError(UpstreamError):
    """Raised when a required environment variable is not set (the router maps it to 503)."""


def _fail(
    action: str,
    message: str,
    cause_type: str,
    status: int | None = None,
    error_class: type[UpstreamError] = UpstreamError,
) -> UpstreamError:
    """Log the failure once and return the error carrying the details the job log line reports."""
    log_handler.error(
        "upstream_failure "
        + format_fields(service=SERVICE_NAME, action=action, outcome="gave_up", error=cause_type, status=status)
    )
    error = error_class(SERVICE_NAME, message)
    error.cause_type = cause_type
    error.status_code = status
    error.model = None
    return error


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise _fail(
            "setup", f"missing required environment variable {name}", "MissingConfig", error_class=MissingConfigError
        )
    return value


def _headers(api_key: str) -> dict[str, str]:
    return {"xi-api-key": api_key}


async def _post(url: str, action: str, **kwargs) -> httpx.Response:
    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            response = await client.post(url, **kwargs)
    except httpx.HTTPError as exc:
        raise _fail(action, f"{action} request failed ({type(exc).__name__})", type(exc).__name__) from None
    status = response.status_code
    if status == 401:
        raise _fail(
            action, f"{action} was rejected with HTTP status 401. Check ELEVENLABS_API_KEY.", "HTTPStatusError", status
        )
    if status >= 400:
        raise _fail(action, f"{action} failed with HTTP status {status}", "HTTPStatusError", status)
    return response


async def synthesize(text: str) -> bytes:
    """Convert text to speech and return the mp3 audio bytes."""
    api_key = _require_env("ELEVENLABS_API_KEY")
    voice_id = _require_env("ELEVENLABS_VOICE_ID")
    model_id = os.getenv("ELEVENLABS_TTS_MODEL", "").strip() or DEFAULT_TTS_MODEL

    response = await _post(
        f"{BASE_URL}/text-to-speech/{voice_id}",
        "narration",
        headers={**_headers(api_key), "Accept": "audio/mpeg"},
        json={"text": text, "model_id": model_id},
    )
    if not response.content:
        raise _fail("narration", "narration returned no audio", "NoContent")
    return response.content


async def transcribe(data: bytes, filename: str) -> str:
    """Transcribe recorded audio and return the transcript text."""
    api_key = _require_env("ELEVENLABS_API_KEY")
    model_id = os.getenv("ELEVENLABS_STT_MODEL", "").strip() or DEFAULT_STT_MODEL

    response = await _post(
        f"{BASE_URL}/speech-to-text",
        "transcription",
        headers=_headers(api_key),
        data={"model_id": model_id},
        files={"file": (filename, data)},
    )
    try:
        text = response.json().get("text")
    except (ValueError, AttributeError):
        raise _fail("transcription", "transcription returned an unreadable response", "UnreadableResponse") from None
    if not isinstance(text, str):
        raise _fail("transcription", "transcription response had no text", "NoContent")
    return text.strip()

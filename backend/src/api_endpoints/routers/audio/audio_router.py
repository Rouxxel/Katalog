"""
Audio router.

POST /api/library/{card_id}/narrate
    Builds a short spoken script for the card (title, summary and, for Verify cards, the overall
    verdict and each claim verdict, at most 1,200 characters), synthesizes it with ElevenLabs and
    caches it as static/audio/<card_id>.mp3. Returns {"audio_url": "/static/audio/<card_id>.mp3"}.
    When the file already exists it is returned without calling ElevenLabs.
    Errors: 404 unknown card, 502 ElevenLabs failure, 503 ElevenLabs is not configured.

POST /api/transcribe
    Multipart upload, field "audio" (max 10 MB; webm, mp3, wav, ogg, mp4 or m4a).
    Returns {"transcript": "<text>"}.
    Errors: 400 empty file, 413 too large, 415 unsupported type, 502 ElevenLabs failure,
    503 ElevenLabs is not configured.
"""

#Native imports
import os
import tempfile
from pathlib import Path, PurePath

#Third-party imports
from fastapi import APIRouter, File, HTTPException, Request, UploadFile

#Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.models.card_models import LibraryCard
from src.resources.clients import elevenlabs_client
from src.resources.clients.elevenlabs_client import MissingConfigError
from src.resources.db import card_repository
from src.resources.errors import UpstreamError
from src.utils.custom_logger import format_fields, log_handler
from src.utils.limiter import limiter as SlowLimiter

"""API ROUTER-----------------------------------------------------------"""
_transcribe = config_loader["endpoints"]["transcribe_endpoint"]
_narrate = config_loader["endpoints"]["narrate_endpoint"]
_settings = config_loader["settings"]

router = APIRouter(prefix=_transcribe["endpoint_prefix"], tags=[_transcribe["endpoint_tag"]])

BACKEND_DIR = Path(__file__).resolve().parents[4]
# Overridable (tests point it at a temporary folder).
AUDIO_DIR = BACKEND_DIR / _settings["static_dir"] / _settings["audio_subdir"]
AUDIO_URL_PREFIX = f"{_settings['static_route']}/{_settings['audio_subdir']}"

MAX_SCRIPT_CHARS = 1200
MAX_CLAIM_CHARS = 160
ALLOWED_AUDIO_EXTENSIONS = {".webm", ".mp3", ".wav", ".ogg", ".mp4", ".m4a"}
ALLOWED_AUDIO_CONTENT_TYPES = {
    "audio/webm", "video/webm",
    "audio/mpeg", "audio/mp3",
    "audio/wav", "audio/x-wav", "audio/wave", "audio/vnd.wave",
    "audio/ogg", "video/ogg", "application/ogg",
    "audio/mp4", "video/mp4", "audio/x-m4a", "audio/m4a",
    "application/octet-stream",
}
VERDICT_WORDS = {
    "VERIFIED": "verified",
    "MOSTLY_ACCURATE": "mostly accurate",
    "DISPUTED": "disputed",
    "MISLEADING": "misleading",
    "UNVERIFIED": "unverified",
}


def _limit(cfg: dict) -> str:
    return f"{cfg['request_limit']}/{cfg['unit_of_time_for_limit']}"


def _sentence(text: str) -> str:
    text = " ".join(text.split())
    if text and text[-1] not in ".!?":
        text += "."
    return text


def _shorten(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rsplit(" ", 1)[0].rstrip(" ,;:.") + "..."


def build_script(card: LibraryCard) -> str:
    """Build the spoken narration for a card, at most MAX_SCRIPT_CHARS characters."""
    parts = [_sentence(card.title), _sentence(card.summary)]
    report = card.verification_report
    if card.mode == "verify" and report is not None:
        parts.append(f"Overall verdict: {VERDICT_WORDS[report.overall_verdict]}.")
        for index, claim in enumerate(report.claims, start=1):
            text = _sentence(_shorten(claim.claim, MAX_CLAIM_CHARS))
            parts.append(f"Claim {index}: {text} Verdict: {VERDICT_WORDS[claim.verdict]}.")

    script = ""
    for part in parts:
        if not part:
            continue
        candidate = f"{script} {part}" if script else part
        if len(candidate) > MAX_SCRIPT_CHARS:
            if not script:
                script = _shorten(part, MAX_SCRIPT_CHARS)
            break
        script = candidate
    return script


def _write_atomically(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as handle:
        handle.write(data)
        temp_name = handle.name
    os.replace(temp_name, path)


def _upstream_http_error(exc: UpstreamError, route: str) -> HTTPException:
    status = 503 if isinstance(exc, MissingConfigError) else 502
    log_handler.error(
        "request_failed "
        + format_fields(
            route=route,
            service=exc.service,
            error=getattr(exc, "cause_type", None) or type(exc).__name__,
            upstream_status=getattr(exc, "status_code", None),
            http_status=status,
        )
    )
    if status == 503:
        return HTTPException(status_code=503, detail="Audio is unavailable: ElevenLabs is not configured")
    return HTTPException(status_code=502, detail="The speech service failed. Try again later")


"""ENDPOINTS-----------------------------------------------------------"""
@router.post(_transcribe["endpoint_route"])
@SlowLimiter.limit(_limit(_transcribe))
async def transcribe(request: Request, audio: UploadFile = File(...)):
    """Transcribe an uploaded recording and return {"transcript": text}."""
    filename = PurePath((audio.filename or "").replace("\\", "/")).name
    extension = PurePath(filename).suffix.lower()
    content_type = (audio.content_type or "").split(";")[0].strip().lower()
    if extension not in ALLOWED_AUDIO_EXTENSIONS or (content_type and content_type not in ALLOWED_AUDIO_CONTENT_TYPES):
        raise HTTPException(status_code=415, detail="Unsupported audio type. Use webm, mp3, wav, ogg, mp4 or m4a")

    max_bytes = _settings["max_audio_bytes"]
    data = await audio.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail="The audio is larger than the 10 MB limit")
    if not data:
        raise HTTPException(status_code=400, detail="The audio file is empty")

    try:
        transcript = await elevenlabs_client.transcribe(data, "recording" + extension)
    except UpstreamError as exc:
        raise _upstream_http_error(exc, "transcribe") from None
    return {"transcript": transcript}


@router.post(_narrate["endpoint_route"])
@SlowLimiter.limit(_limit(_narrate))
async def narrate(request: Request, card_id: str):
    """Return {"audio_url"} for the card's narration, generating and caching it on first use."""
    card = await card_repository.get_card(card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Card not found")

    audio_path = AUDIO_DIR / f"{card.id}.mp3"
    audio_url = f"{AUDIO_URL_PREFIX}/{card.id}.mp3"

    if not audio_path.is_file():
        try:
            audio_bytes = await elevenlabs_client.synthesize(build_script(card))
        except UpstreamError as exc:
            raise _upstream_http_error(exc, "narrate") from None
        _write_atomically(audio_path, audio_bytes)

    if card.audio_url != audio_url:
        await card_repository.set_audio_url(card.id, audio_url)
    return {"audio_url": audio_url}

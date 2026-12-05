"""ElevenLabs client for transcription and narration (stub until implemented)."""

from src.resources.errors import UpstreamError

SERVICE_NAME = "elevenlabs"


async def transcribe(audio: bytes, filename: str) -> str:
    """Transcribe audio to text. Not available yet."""
    raise UpstreamError(SERVICE_NAME, "transcription is not implemented yet")


async def synthesize(text: str) -> bytes:
    """Synthesize narration audio from text. Not available yet."""
    raise UpstreamError(SERVICE_NAME, "narration is not implemented yet")

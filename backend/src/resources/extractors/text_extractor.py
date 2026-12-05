"""Plain text extractor."""

from src.resources.errors import ExtractionError
from src.resources.extractors import ExtractedSource, truncate


async def extract(text: str) -> ExtractedSource:
    """Trim and validate pasted text."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise ExtractionError("The pasted text is empty")
    return ExtractedSource(text=truncate(cleaned), label="Pasted text", source_type="text")

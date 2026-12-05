"""Source extractors and the shared result type they return."""

from dataclasses import dataclass

MAX_CHARS = 12000
TRUNCATION_MARKER = "\n[... truncated]"


@dataclass
class ExtractedSource:
    """Text pulled from one user-supplied source."""

    text: str
    label: str
    source_type: str


def truncate(text: str, max_chars: int = MAX_CHARS) -> str:
    """Cut text to at most max_chars characters and append a marker when cut."""
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + TRUNCATION_MARKER

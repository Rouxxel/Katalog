"""PDF extractor built on pypdf."""

import io

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from src.resources.errors import ExtractionError
from src.resources.extractors import ExtractedSource, truncate


async def extract(data: bytes, filename: str) -> ExtractedSource:
    """Extract page text from a PDF, with [Page n] markers."""
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractionError(f"{filename} is password protected and cannot be read")
        parts = []
        for number, page in enumerate(reader.pages, start=1):
            page_text = (page.extract_text() or "").strip()
            if page_text:
                parts.append(f"[Page {number}]\n{page_text}")
    except ExtractionError:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, OSError, RecursionError, AssertionError) as exc:
        raise ExtractionError(f"{filename} could not be read as a PDF") from exc

    if not parts:
        raise ExtractionError(f"{filename} contains no extractable text (it may be scanned or image-only)")
    return ExtractedSource(text=truncate("\n\n".join(parts)), label=filename, source_type="pdf")

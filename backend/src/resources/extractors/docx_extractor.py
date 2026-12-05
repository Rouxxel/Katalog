"""DOCX extractor built on python-docx."""

import io

from docx import Document

from src.resources.errors import ExtractionError
from src.resources.extractors import ExtractedSource, truncate


async def extract(data: bytes, filename: str) -> ExtractedSource:
    """Extract paragraph and table cell text from a DOCX file."""
    try:
        document = Document(io.BytesIO(data))
        lines = [p.text.strip() for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                for cell in row.cells:
                    cell_text = cell.text.strip()
                    if cell_text:
                        lines.append(cell_text)
    except Exception as exc:  # python-docx surfaces many unrelated errors for corrupt zips/XML
        raise ExtractionError(f"{filename} could not be read as a DOCX file") from exc

    if not lines:
        raise ExtractionError(f"{filename} contains no text")
    return ExtractedSource(text=truncate("\n".join(lines)), label=filename, source_type="docx")

"""Pipeline runner: reads a source, runs the explain or verify pipeline, stores the card and
publishes progress events to the job's event stream.

Event order: ``step`` events (``reading_source`` first, ``binding_card`` last), then ``done`` with the
stored card, or ``error`` with a readable message.
"""

from dataclasses import dataclass, replace

from src.resources.db import card_repository
from src.resources.errors import ExtractionError, UpstreamError
from src.resources.extractors import (
    ExtractedSource,
    docx_extractor,
    pdf_extractor,
    text_extractor,
    url_extractor,
    youtube_extractor,
)
from src.resources.jobs import job_manager
from src.resources.pipelines import explain_pipeline, verify_pipeline
from src.utils.custom_logger import log_handler

STEPS: dict[str, list[tuple[str, str]]] = {
    "explain": [
        ("reading_source", "Reading source"),
        ("consulting_archives", "Consulting the archives"),
        ("drafting_specimen", "Drafting the specimen"),
        ("binding_card", "Binding the card"),
    ],
    "verify": [
        ("reading_source", "Reading source"),
        ("extracting_claims", "Extracting claims"),
        ("consulting_archives", "Consulting the archives"),
        ("weighing_evidence", "Weighing the evidence"),
        ("binding_card", "Binding the card"),
    ],
}

GENERIC_ERROR = "Something went wrong while processing your source. Please try again."


@dataclass
class ProcessRequest:
    """One validated processing request. Text-like sources use ``content``; files use ``data``."""

    mode: str
    source_type: str
    content: str = ""
    data: bytes | None = None
    filename: str = ""


def _publish(job_id: str, event_name: str, data: dict) -> None:
    try:
        job_manager.publish(job_id, event_name, data)
    except KeyError:
        log_handler.warning("Job expired before an event could be published")


def _publish_step(job_id: str, mode: str, key: str) -> None:
    steps = STEPS[mode]
    for position, (step_key, label) in enumerate(steps, start=1):
        if step_key == key:
            _publish(job_id, "step", {"index": position, "total": len(steps), "key": key, "label": label})
            return


async def _extract(request: ProcessRequest) -> ExtractedSource:
    source_type = request.source_type
    if source_type in ("text", "voice"):
        source = await text_extractor.extract(request.content)
        return replace(source, source_type=source_type)
    if source_type == "url":
        return await url_extractor.extract(request.content)
    if source_type == "youtube":
        return await youtube_extractor.extract(request.content)
    if source_type in ("pdf", "docx"):
        extractor = pdf_extractor if source_type == "pdf" else docx_extractor
        return await extractor.extract(request.data or b"", request.filename)
    raise ExtractionError("This kind of source is not supported")


async def run(job_id: str, request: ProcessRequest) -> None:
    """Process ``request`` and publish its events to ``job_id``. Never raises."""
    mode = request.mode

    def report_step(key: str) -> None:
        _publish_step(job_id, mode, key)

    try:
        _publish_step(job_id, mode, "reading_source")
        source = await _extract(request)
        pipeline = explain_pipeline if mode == "explain" else verify_pipeline
        draft = await pipeline.run(source, report_step)
        _publish_step(job_id, mode, "binding_card")
        card = await card_repository.insert_card(draft)
        _publish(job_id, "done", {"card": card.model_dump(mode="json")})
    except ExtractionError as exc:
        _publish(job_id, "error", {"message": exc.message})
    except UpstreamError as exc:
        message = f"The {exc.service} service could not complete the request: {exc.message}"
        _publish(job_id, "error", {"message": message})
    except Exception as exc:
        # Log only the exception type so request content never reaches the logs.
        log_handler.error(f"Unexpected failure while processing a job ({type(exc).__name__})")
        _publish(job_id, "error", {"message": GENERIC_ERROR})

"""Pipeline runner: reads a source, runs the explain or verify pipeline, stores the card and
publishes progress events to the job's event stream.

Event order: ``step`` events (``reading_source`` first, ``binding_card`` last), then ``done`` with the
stored card, or ``error`` with a readable message.
"""

import time
from dataclasses import dataclass, replace

from src.models.card_models import ResearchDepth
from src.resources.db import card_repository
from src.resources.errors import ExtractionError, UpstreamError
from src.resources.extractors import (
    ExtractedSource,
    docx_extractor,
    image_extractor,
    pdf_extractor,
    text_extractor,
    url_extractor,
    youtube_extractor,
)
from src.resources.jobs import job_manager
from src.resources.pipelines import (
    explain_pipeline,
    library_decisions,
    publication,
    scholarly_evidence,
    verify_pipeline,
)
from src.utils.custom_logger import format_fields, log_handler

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

SAFE_EXTRACTION_ERRORS = {
    "The pasted text is empty", "No transcript is available for this video.",
    "No readable text was found at that link.", "Enter a valid YouTube video link.",
}

GENERIC_ERROR = "Something went wrong while processing your source. Please try again."
UPSTREAM_SERVICES = {"nebius", "tavily", "openalex", "elevenlabs"}


@dataclass
class ProcessRequest:
    """One validated processing request. Text-like sources use ``content``; files use ``data``."""

    mode: str
    source_type: str
    content: str = ""
    data: bytes | None = None
    filename: str = ""
    note: str = ""
    parent_id: str | None = None
    context_id: str | None = None
    focus: str = ""
    research_depth: ResearchDepth = "standard"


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
    if source_type == "image":
        return await image_extractor.extract(request.data or b"", request.filename, request.note)
    raise ExtractionError("This kind of source is not supported")


def _log_failure(job_id: str, request: ProcessRequest, step: str, seconds: float, exc: Exception) -> None:
    """Write one greppable ERROR line. Only identifiers and exception details, never source text."""
    if isinstance(exc, UpstreamError):
        service = exc.service if exc.service in UPSTREAM_SERVICES else "upstream"
        error = getattr(exc, "cause_type", None) or type(exc).__name__
    elif isinstance(exc, ExtractionError):
        service = "extractor"
        error = type(exc).__name__
    else:
        service = "internal"
        error = type(exc).__name__
    log_handler.error(
        "job_failed "
        + format_fields(
            job_id=job_id,
            mode=request.mode,
            source_type=request.source_type,
            step=step,
            service=service,
            error=error,
            status=getattr(exc, "status_code", None),
            model=getattr(exc, "model", None),
            seconds=f"{seconds:.2f}",
        )
    )


async def run(job_id: str, request: ProcessRequest) -> None:
    """Process ``request`` and publish its events to ``job_id``. Never raises."""
    mode = request.mode
    current_step = "reading_source"
    started = time.perf_counter()
    log_handler.info("job_started " + format_fields(job_id=job_id, mode=mode, source_type=request.source_type))

    def report_step(key: str) -> None:
        nonlocal current_step
        current_step = key
        _publish_step(job_id, mode, key)

    try:
        report_step("reading_source")
        source = await _extract(request)
        publication.check_input(source.text)
        publication.check_input(request.note)
        text = request.focus or source.text
        excluded = {request.parent_id, request.context_id}
        # Documents can hit only when their entire extracted content matches a single title/claim.
        # Source-specific notes and external URLs still need independent research.
        candidate = None
        if (
            request.research_depth == "standard"
            and not request.note
            and request.source_type in ("text", "voice", "pdf", "docx")
        ):
            candidate = await library_decisions.equivalent(
                text, mode, excluded, compare=request.source_type in ("text", "voice")
            )
        if candidate is not None and request.parent_id:
            try:
                await card_repository.link_followup(request.parent_id, candidate.id)
            except ValueError:
                candidate = None  # An ancestor cannot become a child. Research the question independently.
        if candidate is None:
            pipeline = explain_pipeline if mode == "explain" else verify_pipeline
            source = replace(source, text=text, label=publication.LABELS[request.source_type])
            extra = {"note": request.note} if request.note else {}
            if request.research_depth == "scholarly":
                extra["research_depth"] = request.research_depth
            draft = await pipeline.run(source, report_step, **extra)
            draft = publication.sanitize(draft)
            await publication.review_publication(draft, source.text, request.note or request.content)
            report_step("binding_card")
            card = await card_repository.insert_card(draft, parent_id=request.parent_id)
        else:
            report_step("binding_card")
            card = candidate
        _publish(job_id, "done", {"card": card.model_dump(mode="json"), "reused": candidate is not None})
        seconds = f"{time.perf_counter() - started:.2f}"
        log_handler.info(
            "job_finished " + format_fields(job_id=job_id, mode=mode, source_type=request.source_type, seconds=seconds)
        )
    except publication.PublicationRefused as exc:
        log_handler.warning(
            "job_publication_refused "
            + format_fields(
                job_id=job_id,
                mode=mode,
                source_type=request.source_type,
                step=current_step,
                reason=exc.reason.value,
            )
        )
        _publish(job_id, "error", {"message": publication.PRIVACY_MESSAGE})
    except ExtractionError as exc:
        _log_failure(job_id, request, current_step, time.perf_counter() - started, exc)
        message = exc.message if exc.message in SAFE_EXTRACTION_ERRORS else "This source could not be read."
        _publish(job_id, "error", {"message": message})
    except UpstreamError as exc:
        _log_failure(job_id, request, current_step, time.perf_counter() - started, exc)
        if exc.service == "openalex":
            message = (
                scholarly_evidence.INSUFFICIENT
                if exc.message == scholarly_evidence.INSUFFICIENT
                else "Scholarly research could not reach OpenAlex. Try again later or choose Standard."
            )
            _publish(job_id, "error", {"message": message})
            return
        # Only repeat known static reasons or a message constructed from server configuration.
        safe_reason = exc.message if exc.message in {"No sources found", "No checkable claims found"} else ""
        if getattr(exc, "status_code", None) == 404 and exc.service == "nebius":
            safe_reason = "The selected model was not found. Check NEBIUS_MODEL."
        service = exc.service if exc.service in UPSTREAM_SERVICES else "upstream"
        message = f"The {service} service could not complete the request. {safe_reason}".strip()
        _publish(job_id, "error", {"message": message})
    except Exception as exc:
        _log_failure(job_id, request, current_step, time.perf_counter() - started, exc)
        _publish(job_id, "error", {"message": GENERIC_ERROR})

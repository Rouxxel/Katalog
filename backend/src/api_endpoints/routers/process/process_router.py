"""
Process router.

POST /api/process and POST /api/process-file validate the input, create a job and start the pipeline
in the background (202 with the job id). GET /api/jobs/{job_id}/events streams the job's progress as
Server-Sent Events.
"""

#Native imports
import asyncio
import hashlib
import os
import secrets
from collections import OrderedDict
from collections.abc import AsyncIterator
from pathlib import PurePath
from uuid import UUID

#Third-party imports
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

#Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.models.card_models import NOTE_MAX_LENGTH, ResearchDepth, clean_note
from src.resources.clients import nebius_client
from src.resources.db import card_repository
from src.resources.errors import UpstreamError
from src.resources.extractors import image_extractor
from src.resources.jobs import job_manager
from src.resources.pipelines import library_decisions, pipeline_runner, publication
from src.resources.pipelines.pipeline_runner import ProcessRequest
from src.utils.limiter import limiter as SlowLimiter

"""API ROUTER-----------------------------------------------------------"""
_process = config_loader["endpoints"]["process_endpoint"]
_process_file = config_loader["endpoints"]["process_file_endpoint"]
_events = config_loader["endpoints"]["job_events_endpoint"]
_settings = config_loader["settings"]

router = APIRouter(prefix=_process["endpoint_prefix"], tags=[_process["endpoint_tag"]])

MODES = ("explain", "verify")
TEXT_SOURCE_TYPES = ("text", "url", "youtube", "voice")
FILE_SOURCE_TYPES = {".pdf": "pdf", ".docx": "docx", **{ext: "image" for ext in image_extractor.IMAGE_EXTENSIONS}}
SVG_MESSAGE = "SVG images are not supported; upload PNG, JPG, WEBP or GIF"
REQUIRED_KEYS = ("NEBIUS_API_KEY", "TAVILY_API_KEY")
SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}

# Keep references so background jobs are not garbage collected before they finish.
_background_tasks: set[asyncio.Task] = set()


class FollowupBody(BaseModel):
    mode: str
    question: str
    context_card_id: str | None = None
    research_depth: ResearchDepth = "standard"


class ProcessBody(BaseModel):
    mode: str = ""
    source_type: str = ""
    content: str = ""
    note: str | None = None
    research_depth: ResearchDepth = "standard"


def _limit(cfg: dict) -> str:
    return f"{cfg['request_limit']}/{cfg['unit_of_time_for_limit']}"


def _check_mode(mode: str) -> None:
    if mode not in MODES:
        raise HTTPException(status_code=400, detail="mode must be 'explain' or 'verify'")


def _check_note(raw: str | None) -> str:
    note = clean_note(raw) or ""
    if len(note) > NOTE_MAX_LENGTH:
        raise HTTPException(status_code=400, detail=f"note must be at most {NOTE_MAX_LENGTH} characters")
    return note


def _check_image(extension: str, data: bytes) -> None:
    """Images must be PNG, JPG, WEBP or GIF by their bytes as well as by extension, and the vision model must be set."""
    if extension == ".svg" or image_extractor.looks_like_svg(data):
        raise HTTPException(status_code=415, detail=SVG_MESSAGE)
    if image_extractor.detect_image_type(data) is None:
        raise HTTPException(status_code=415, detail="The file content is not a PNG, JPG, WEBP or GIF image")
    if not nebius_client.vlm_model():
        raise HTTPException(status_code=400, detail="Image input needs NEBIUS_VLM_MODEL to be configured")


def _check_keys(research_depth: ResearchDepth, source_type: str) -> None:
    keys = REQUIRED_KEYS
    if research_depth == "scholarly":
        if not os.getenv("OPENALEX_API_KEY", "").strip():
            raise HTTPException(status_code=503, detail="Scholarly research is unavailable: OpenAlex is not configured")
        # Tavily still reads the original page for URL submissions.
        if source_type != "url":
            keys = ("NEBIUS_API_KEY",)
    if any(not os.getenv(name, "").strip() for name in keys):
        raise HTTPException(status_code=503, detail="Processing is unavailable: a required API key is not configured")


# This keyed digest coordinates concurrent identical work in the single Render worker. Remove it on completion.
_active_jobs: dict[bytes, str] = {}
_digest_key = secrets.token_bytes(32)
_retries: OrderedDict[tuple[str, ResearchDepth, bytes], str] = OrderedDict()


def _retry_key(request: Request, research_depth: ResearchDepth):
    raw = request.headers.get("Idempotency-Key")
    if raw is None:
        return None
    try:
        identifier = UUID(raw)
        if identifier.version != 4:
            raise ValueError()
    except ValueError:
        raise HTTPException(status_code=400, detail="Idempotency-Key must be a random UUID v4") from None
    return request.url.path, research_depth, hashlib.blake2b(identifier.bytes, key=_digest_key).digest()


def _existing_job(key):
    if key is None:
        return None
    job_id = _retries.get(key)
    if job_id and job_manager.exists(job_id):
        return {"job_id": job_id}
    _retries.pop(key, None)
    return None


def _remember(key, job_id):
    if key is not None:
        _retries[key] = job_id
        if len(_retries) > 4096:
            _retries.popitem(last=False)
    return {"job_id": job_id}


def _start_job(process_request: ProcessRequest, retry_key=None) -> dict:
    digest = hashlib.blake2b(key=_digest_key)
    for part in (process_request.mode, process_request.research_depth, process_request.source_type,
                 process_request.parent_id or "",
                 process_request.context_id or "", process_request.content, process_request.note):
        encoded = part.encode()
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
    digest.update(process_request.data or b"")
    key = digest.digest()
    previous = _existing_job(retry_key)
    if previous:
        return previous
    if key in _active_jobs:
        return _remember(retry_key, _active_jobs[key])
    job_id = job_manager.create_job()
    _active_jobs[key] = job_id
    task = asyncio.create_task(pipeline_runner.run(job_id, process_request))
    _background_tasks.add(task)

    def finished(task):
        _background_tasks.discard(task)
        _active_jobs.pop(key, None)

    task.add_done_callback(finished)
    return _remember(retry_key, job_id)


def _check_public_input(*values):
    try:
        for value in values:
            publication.check_input(value)
    except publication.PublicationRefused:
        raise HTTPException(status_code=400, detail=publication.PRIVACY_MESSAGE) from None


"""ENDPOINTS-----------------------------------------------------------"""
@router.post(_process["endpoint_route"], status_code=202)
@SlowLimiter.limit(_limit(_process))
async def process(request: Request, body: ProcessBody):
    _check_mode(body.mode)
    if body.source_type not in TEXT_SOURCE_TYPES:
        raise HTTPException(status_code=400, detail="source_type must be text, url, youtube or voice")
    if not body.content.strip():
        raise HTTPException(status_code=400, detail="content must not be empty")
    note = _check_note(body.note)
    _check_public_input(body.content, note)
    key = _retry_key(request, body.research_depth)
    if previous := _existing_job(key):
        return previous
    if (
        body.research_depth == "standard"
        and body.source_type in ("text", "voice")
        and not note
        and not all(os.getenv(k, "").strip() for k in REQUIRED_KEYS)
    ):
        hit = await library_decisions.equivalent(body.content, body.mode, compare=False)
        if hit:
            job_id = job_manager.create_job()
            job_manager.publish(job_id, "done", {"card": hit.model_dump(mode="json"), "reused": True})
            return _remember(key, job_id)
    _check_keys(body.research_depth, body.source_type)
    submission = ProcessRequest(
        mode=body.mode, source_type=body.source_type, content=body.content, note=note,
        research_depth=body.research_depth,
    )
    return _start_job(submission, key)


@router.post(_process_file["endpoint_route"], status_code=202)
@SlowLimiter.limit(_limit(_process_file))
async def process_file(
    request: Request, file: UploadFile = File(...), mode: str = Form(""), note: str = Form(""),
    research_depth: ResearchDepth = Form("standard"),
):
    _check_mode(mode)
    clean = _check_note(note)
    _check_public_input(clean)
    key = _retry_key(request, research_depth)
    if previous := _existing_job(key):
        return previous
    filename = PurePath((file.filename or "").replace("\\", "/")).name
    extension = PurePath(filename).suffix.lower()
    if extension == ".svg":
        raise HTTPException(status_code=415, detail=SVG_MESSAGE)
    source_type = FILE_SOURCE_TYPES.get(extension)
    if source_type is None:
        raise HTTPException(
            status_code=415, detail="Only PDF, DOCX and image (PNG, JPG, WEBP, GIF) files are supported"
        )
    max_bytes = _settings["max_upload_bytes"]
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail="The file is larger than the 10 MB limit")
    if not data:
        raise HTTPException(status_code=400, detail="The file is empty")
    if source_type == "image":
        _check_image(extension, data)
    _check_keys(research_depth, source_type)
    return _start_job(ProcessRequest(mode=mode, source_type=source_type, data=data,
                                     filename="upload" + extension, note=clean, research_depth=research_depth), key)


@router.get(_events["endpoint_route"])
@SlowLimiter.limit(_limit(_events))
async def job_events(request: Request, job_id: str):
    if not job_manager.exists(job_id):
        raise HTTPException(status_code=404, detail="Job not found")

    async def stream() -> AsyncIterator[str]:
        try:
            async for event_name, data in job_manager.subscribe(job_id):
                yield job_manager.format_sse(event_name, data)
        except KeyError:
            return

    return StreamingResponse(stream(), media_type="text/event-stream", headers=SSE_HEADERS)


@router.post("/library/{parent_id}/followups", status_code=202)
@SlowLimiter.limit(_limit(_process))
async def submit_followup(request: Request, parent_id: str, body: FollowupBody):
    _check_mode(body.mode)
    question = body.question.strip()
    if not 0 < len(question) <= 2000:
        raise HTTPException(status_code=400, detail="A follow-up question must contain 1 to 2000 characters")
    _check_public_input(question)
    key = _retry_key(request, body.research_depth)
    if previous := _existing_job(key):
        return previous
    parent = await card_repository.get_card(parent_id)
    if parent is None:
        raise HTTPException(status_code=404, detail="Book not found")
    context = None
    if body.context_card_id:
        if not await card_repository.is_followup(parent_id, body.context_card_id):
            raise HTTPException(status_code=400, detail="Select an answer linked to this book")
        context = await card_repository.get_card(body.context_card_id)
    # A previously published answer linked to this root already passed its topic check.
    # Recognize an unambiguous standalone title or claim without a paid classifier call.
    if body.research_depth == "standard":
        already_linked = await library_decisions.known_followup(parent_id, question, body.mode)
        if already_linked:
            job_id = job_manager.create_job()
            job_manager.publish(job_id, "done", {"card": already_linked.model_dump(mode="json"), "reused": True})
            return _remember(key, job_id)
    _check_keys(body.research_depth, "text")
    try:
        decision, focus = await library_decisions.topic(parent, context, question)
    except UpstreamError:
        raise HTTPException(status_code=503, detail="The topic check is temporarily unavailable") from None
    if decision != "accept":
        return JSONResponse({"decision": decision}, status_code=200)
    _check_public_input(focus)
    submission = ProcessRequest(
        mode=body.mode, source_type="text", content=question, parent_id=parent_id,
        context_id=body.context_card_id, focus=focus, research_depth=body.research_depth,
    )
    return _start_job(submission, key)

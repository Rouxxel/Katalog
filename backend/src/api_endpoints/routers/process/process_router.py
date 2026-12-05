"""
Process router.

POST /api/process and POST /api/process-file validate the input, create a job and start the pipeline
in the background (202 with the job id). GET /api/jobs/{job_id}/events streams the job's progress as
Server-Sent Events.
"""

#Native imports
import asyncio
import os
from collections.abc import AsyncIterator
from pathlib import PurePath

#Third-party imports
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

#Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.models.card_models import NOTE_MAX_LENGTH, clean_note
from src.resources.clients import nebius_client
from src.resources.extractors import image_extractor
from src.resources.jobs import job_manager
from src.resources.pipelines import pipeline_runner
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


class ProcessBody(BaseModel):
    mode: str = ""
    source_type: str = ""
    content: str = ""
    note: str | None = None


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


def _check_keys() -> None:
    missing = [name for name in REQUIRED_KEYS if not os.getenv(name, "").strip()]
    if missing:
        raise HTTPException(status_code=503, detail="Processing is unavailable: a required API key is not configured")


def _start_job(process_request: ProcessRequest) -> dict:
    job_id = job_manager.create_job()
    task = asyncio.create_task(pipeline_runner.run(job_id, process_request))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return {"job_id": job_id}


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
    _check_keys()
    return _start_job(ProcessRequest(mode=body.mode, source_type=body.source_type, content=body.content, note=note))


@router.post(_process_file["endpoint_route"], status_code=202)
@SlowLimiter.limit(_limit(_process_file))
async def process_file(request: Request, file: UploadFile = File(...), mode: str = Form(""), note: str = Form("")
):
    _check_mode(mode)
    clean = _check_note(note)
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
    _check_keys()
    return _start_job(ProcessRequest(mode=mode, source_type=source_type, data=data, filename=filename, note=clean))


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

"""
Process router (placeholder).

POST /api/process, POST /api/process-file and GET /api/jobs/{job_id}/events
return 501 until the processing pipeline is implemented.
"""

#Third-party imports
from fastapi import APIRouter, HTTPException, Request

#Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.utils.limiter import limiter as SlowLimiter

"""API ROUTER-----------------------------------------------------------"""
_process = config_loader["endpoints"]["process_endpoint"]
_process_file = config_loader["endpoints"]["process_file_endpoint"]
_events = config_loader["endpoints"]["job_events_endpoint"]

router = APIRouter(prefix=_process["endpoint_prefix"], tags=[_process["endpoint_tag"]])


def _limit(cfg: dict) -> str:
    return f"{cfg['request_limit']}/{cfg['unit_of_time_for_limit']}"


"""ENDPOINTS-----------------------------------------------------------"""
@router.post(_process["endpoint_route"], status_code=202)
@SlowLimiter.limit(_limit(_process))
async def process(request: Request):
    raise HTTPException(status_code=501, detail="Not implemented")


@router.post(_process_file["endpoint_route"], status_code=202)
@SlowLimiter.limit(_limit(_process_file))
async def process_file(request: Request):
    raise HTTPException(status_code=501, detail="Not implemented")


@router.get(_events["endpoint_route"])
@SlowLimiter.limit(_limit(_events))
async def job_events(request: Request, job_id: str):
    raise HTTPException(status_code=501, detail="Not implemented")

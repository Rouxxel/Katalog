"""
Audio router (placeholder).

POST /api/transcribe and POST /api/library/{card_id}/narrate return 501 until
the ElevenLabs integration is implemented.
"""

#Third-party imports
from fastapi import APIRouter, HTTPException, Request

#Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.utils.limiter import limiter as SlowLimiter

"""API ROUTER-----------------------------------------------------------"""
_transcribe = config_loader["endpoints"]["transcribe_endpoint"]
_narrate = config_loader["endpoints"]["narrate_endpoint"]

router = APIRouter(prefix=_transcribe["endpoint_prefix"], tags=[_transcribe["endpoint_tag"]])


def _limit(cfg: dict) -> str:
    return f"{cfg['request_limit']}/{cfg['unit_of_time_for_limit']}"


"""ENDPOINTS-----------------------------------------------------------"""
@router.post(_transcribe["endpoint_route"])
@SlowLimiter.limit(_limit(_transcribe))
async def transcribe(request: Request):
    raise HTTPException(status_code=501, detail="Not implemented")


@router.post(_narrate["endpoint_route"])
@SlowLimiter.limit(_limit(_narrate))
async def narrate(request: Request, card_id: str):
    raise HTTPException(status_code=501, detail="Not implemented")

"""
Library router (placeholder).

GET /api/library and GET /api/library/{card_id} return 501 until the card
repository is implemented.
"""

#Third-party imports
from fastapi import APIRouter, HTTPException, Request

#Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.utils.limiter import limiter as SlowLimiter

"""API ROUTER-----------------------------------------------------------"""
_list = config_loader["endpoints"]["library_list_endpoint"]
_detail = config_loader["endpoints"]["library_detail_endpoint"]

router = APIRouter(prefix=_list["endpoint_prefix"], tags=[_list["endpoint_tag"]])


def _limit(cfg: dict) -> str:
    return f"{cfg['request_limit']}/{cfg['unit_of_time_for_limit']}"


"""ENDPOINTS-----------------------------------------------------------"""
@router.get(_list["endpoint_route"])
@SlowLimiter.limit(_limit(_list))
async def list_library(request: Request):
    raise HTTPException(status_code=501, detail="Not implemented")


@router.get(_detail["endpoint_route"])
@SlowLimiter.limit(_limit(_detail))
async def get_library_card(request: Request, card_id: str):
    raise HTTPException(status_code=501, detail="Not implemented")

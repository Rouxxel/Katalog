"""
Library router.

GET /api/library lists stored cards newest first, with optional filters.
GET /api/library/{card_id} returns one card and the ids of related cards.
"""

#Third-party imports
from fastapi import APIRouter, HTTPException, Query, Request

#Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.models.card_models import CardMode, LibraryCard, SourceType
from src.resources.db import card_repository
from src.utils.limiter import limiter as SlowLimiter

"""API ROUTER-----------------------------------------------------------"""
_list = config_loader["endpoints"]["library_list_endpoint"]
_detail = config_loader["endpoints"]["library_detail_endpoint"]

router = APIRouter(prefix=_list["endpoint_prefix"], tags=[_list["endpoint_tag"]])

MAX_QUERY_LENGTH = 200


def _limit(cfg: dict) -> str:
    return f"{cfg['request_limit']}/{cfg['unit_of_time_for_limit']}"


"""ENDPOINTS-----------------------------------------------------------"""
@router.get(_list["endpoint_route"], response_model=list[LibraryCard])
@SlowLimiter.limit(_limit(_list))
async def list_library(
    request: Request,
    mode: CardMode | None = None,
    source_type: SourceType | None = None,
    q: str | None = Query(default=None, max_length=MAX_QUERY_LENGTH),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    """Return cards newest first. q matches title, summary and tags."""
    return await card_repository.list_cards(mode, source_type, q, limit=limit, offset=offset)


@router.get(_detail["endpoint_route"])
@SlowLimiter.limit(_limit(_detail))
async def get_library_card(request: Request, card_id: str):
    """Return the card and up to 5 related card ids, or 404 for an unknown id."""
    card = await card_repository.get_card(card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Card not found")
    return {"card": card, "related_ids": await card_repository.related_ids(card_id)}


@router.get("/library/{parent_id}/followups", response_model=list[LibraryCard])
@SlowLimiter.limit(_limit(_list))
async def list_followups(request: Request, parent_id: str, limit: int = Query(default=20, ge=1, le=100),
                         offset: int = Query(default=0, ge=0)):
    if await card_repository.get_card(parent_id) is None:
        raise HTTPException(status_code=404, detail="Book not found")
    return await card_repository.list_followups(parent_id, limit, offset)

"""
Health router.

GET /api/health reports service status and which external API keys are configured.
"""

#Native imports
import os

#Third-party imports
from fastapi import APIRouter, Request

#Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.resources.db import card_repository
from src.utils.limiter import limiter as SlowLimiter

"""API ROUTER-----------------------------------------------------------"""
_cfg = config_loader["endpoints"]["health_endpoint"]

router = APIRouter(prefix=_cfg["endpoint_prefix"], tags=[_cfg["endpoint_tag"]])


def _key_is_set(env_name: str) -> bool:
    return bool(os.getenv(env_name, "").strip())


"""ENDPOINT-----------------------------------------------------------"""
@router.get(_cfg["endpoint_route"])
@SlowLimiter.limit(f"{_cfg['request_limit']}/{_cfg['unit_of_time_for_limit']}")
async def health(request: Request):
    """Return API status. Service flags are True when the matching API key is set."""
    return {
        "status": "ok",
        "library_count": await card_repository.count(),
        "services": {
            "nebius": _key_is_set("NEBIUS_API_KEY"),
            "tavily": _key_is_set("TAVILY_API_KEY"),
            "elevenlabs": _key_is_set("ELEVENLABS_API_KEY"),
        },
    }

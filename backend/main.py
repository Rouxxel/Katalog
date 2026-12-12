"""
#############################################################################
### Main backend file
###
### @file main.py
### @author Sebastian Russo
### @date 2025
#############################################################################

This module initializes the FastAPI backend locally for development.
It sets up routers, CORS, static files, custom logger, rate limiter, and loads environment variables.
"""

#Native imports
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

#Third-party imports
import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded

#Other files imports
from src.api_endpoints.root_endpoint import router as root_router
from src.api_endpoints.routers.audio.audio_router import router as audio_router
from src.api_endpoints.routers.library.library_router import router as library_router
from src.api_endpoints.routers.process.process_router import router as process_router
from src.api_endpoints.routers.system.health_router import router as health_router

#Json files
from src.core_specs.configuration.config_loader import config_loader
from src.core_specs.data.data_loader import data_loader

#Resources imports
from src.resources.cache.redis_client import close_redis
from src.resources.db import postgres
from src.resources.seed import seed_loader
from src.utils.custom_logger import log_handler
from src.utils.limiter import limiter
from src.utils.request_limiter import rate_limit_handler

#Load .env (resource modules also load it when imported)
load_dotenv()

"""PATHS-----------------------------------------------------------"""
BACKEND_DIR = Path(__file__).resolve().parent
STATIC_DIR = BACKEND_DIR / config_loader["settings"]["static_dir"]
AUDIO_DIR = STATIC_DIR / config_loader["settings"]["audio_subdir"]


def get_cors_origins() -> list[str]:
    """Allowed CORS origins from CORS_ORIGINS (comma separated)."""
    raw = os.getenv("CORS_ORIGINS", config_loader["settings"]["default_cors_origins"])
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def get_cors_origin_regex() -> str | None:
    """Optional CORS_ORIGIN_REGEX (for example preview domains); None when unset or blank."""
    raw = os.getenv("CORS_ORIGIN_REGEX", "").strip()
    if not raw:
        return None
    try:
        re.compile(raw)
    except re.error as exc:
        raise ValueError(f"CORS_ORIGIN_REGEX is not a valid regular expression: {exc}") from None
    return raw


def get_server_port() -> int:
    """Port to bind: the PORT variable that hosts such as Render set, else the configured port."""
    raw = os.getenv("PORT", "").strip()
    if not raw:
        return config_loader["network"]["server_port"]
    try:
        port = int(raw)
    except ValueError:
        raise ValueError(f"PORT must be an integer, got {raw!r}") from None
    if not 1 <= port <= 65535:
        raise ValueError(f"PORT must be between 1 and 65535, got {port}")
    return port


def get_server_options() -> dict:
    """Keyword arguments for uvicorn.run.

    Forwarded headers are trusted from any proxy ("*") so the rate limiter, which keys on the client
    address, sees the real client IP behind the host proxy instead of the proxy address.
    """
    network = config_loader["network"]
    return {
        "host": network["host"],
        "port": get_server_port(),
        "reload": network["reload"],
        "workers": network["workers"],
        "access_log": False,
        "proxy_headers": network["proxy_headers"],
        "forwarded_allow_ips": "*",
    }


"""API APP-----------------------------------------------------------"""
#Lifespan event manager (startup and shutdown)
@asynccontextmanager
async def lifespan(app: FastAPI):
    port = get_server_port()
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    log_handler.info(f"Katalog API server starting on port {port}")
    try:
        using_postgres = bool(postgres.runtime_url())
        try:
            await seed_loader.load_if_empty()
        except Exception as exc:
            log_handler.error(f"Seed data could not be loaded ({type(exc).__name__})")
            if using_postgres:
                raise RuntimeError("The public library database is unavailable or requires migration") from None
        yield
    finally:
        postgres.close_pool()
        close_redis()
        log_handler.info("Katalog API server shutting down")

#Create FastAPI app
app = FastAPI(
    lifespan=lifespan, 
    title=os.getenv("API_TITLE", "Katalog API"),
    version=os.getenv("API_VERSION", "1.0.0"),
    description=os.getenv("API_DESCRIPTION", "Katalog backend API")
)

"""VARIOUS-----------------------------------------------------------"""
#Setup rate limiter
app.state.limiter = limiter

#Add global exception handler for rate limits
app.add_exception_handler(RateLimitExceeded, rate_limit_handler)

#CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_origin_regex=get_cors_origin_regex(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    # Pydantic's default response can echo raw inputs and submitted fields.
    return JSONResponse({"detail": "Invalid request parameters"}, status_code=422)


@app.middleware("http")
async def anonymous_server_errors(request, call_next):
    try:
        return await call_next(request)
    except Exception as exc:
        log_handler.error("request_failed error=%s", type(exc).__name__)
        return JSONResponse({"detail": "The request could not be completed"}, status_code=500)


#Static files (cached narration audio); the folder must exist before mounting
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
app.mount(config_loader["settings"]["static_route"], StaticFiles(directory=STATIC_DIR), name="static")

"""Routers-----------------------------------------------------------"""
#Root
app.include_router(root_router)
#System
app.include_router(health_router)


@app.get("/health")
async def wakeup():
    """Lightweight liveness signal for the website, including during a database outage."""
    return {"status": "ok"}


#Process
app.include_router(process_router)
#Library
app.include_router(library_router)
#Audio
app.include_router(audio_router)


"""Start server-----------------------------------------------------------"""
if __name__ == "__main__":
    uvicorn.run(config_loader["network"]["uvicorn_app_reference"], **get_server_options())
    
    log_handler(f"Loaded configuration: \n {config_loader}")
    log_handler(f"Loaded data: \n {data_loader}")
    #available at: http://127.0.0.1:8000/docs

"""
#############################################################################
### Main backend file
###
### @file main.py
### @author Sebastian Russo
### @date 2025
#############################################################################

This module initializes the FastAPI backend locally for development.
It sets up routers, custom logger, rate limiter, and loads environment variables.
"""

#Native imports
import os
from contextlib import asynccontextmanager

#Third-party imports
import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI
from slowapi.errors import RateLimitExceeded

#Other files imports
from src.api_endpoints.root_endpoint import router as root_router

#Json files
from src.core_specs.configuration.config_loader import config_loader
from src.core_specs.data.data_loader import data_loader

#Resources imports
from src.resources.cache.redis_client import close_redis
from src.utils.custom_logger import log_handler
from src.utils.limiter import limiter
from src.utils.request_limiter import rate_limit_handler

#Load .env (resource modules also load it when imported)
load_dotenv()

"""API APP-----------------------------------------------------------"""
#Lifespan event manager (startup and shutdown)
@asynccontextmanager
async def lifespan(app: FastAPI):
    port = config_loader["network"]["server_port"]
    log_handler.info(f"Katalog API server starting on port {port}")
    yield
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

"""Routers-----------------------------------------------------------"""
#Root
app.include_router(root_router)


"""Start server-----------------------------------------------------------"""
if __name__ == "__main__":
    port = config_loader["network"]["server_port"]
    
    uvicorn.run(
        config_loader["network"]["uvicorn_app_reference"],
        host=config_loader["network"]["host"],
        port=config_loader["network"]["server_port"],
        reload=config_loader["network"]["reload"],
        workers=config_loader["network"]["workers"],
        proxy_headers=config_loader["network"]["proxy_headers"]
    )
    
    log_handler(f"Loaded configuration: \n {config_loader}")
    log_handler(f"Loaded data: \n {data_loader}")
    #available at: http://127.0.0.1:8000/docs

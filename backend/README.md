# Katalog API

FastAPI backend for Katalog. It ships with Docker support, rate limiting, structured logging, RSA helpers and an optional Redis cache (disabled by default).

## Project Structure

```
backend/
  src/
    api_endpoints/
      routers/                  # Add route groups here
      root_endpoint.py          # GET / health check
    core_specs/
      configuration/            # config_file.json + config_loader.py
      data/                     # general_data.json + data_loader.py
    resources/
      cache/                    # Optional Redis cache (redis_client.py, redis_service.py)
      db/, mock_db_jsons/       # Reserved for migrations and mock data
    utils/                      # Logger, limiter, validators, crypto and file helpers
  main.py                       # Application entry point
  requirements.txt              # Python dependencies (UTF-8)
  start.sh / start.bat          # Dev setup and launch scripts
  DOCKERFILE, docker-compose.yml
  (sample env file)             # Environment variable placeholders
```

## Quick Start

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp <sample env file> .env         # Windows: copy <sample env file> .env
python main.py                    # or: uvicorn main:app --reload
```

- API: http://localhost:8000
- Swagger UI: http://localhost:8000/docs

### Docker

Run `docker-compose up --build` from the `backend/` folder.

## Configuration

- `.env` holds secrets and runtime settings. Copy the sample env file in this folder and fill in real values. Never commit `.env`.
- `src/core_specs/configuration/config_file.json` holds network, logging and per-endpoint rate limits.
- Redis is optional. Set `REDIS_ENABLED=true` (and the `REDIS_*` values) to enable it. When disabled, the cache helpers return `None` / `False`.

## Adding an endpoint

1. Add an entry under `endpoints` in `config_file.json` (prefix, tag, route, rate limit).
2. Create a router under `src/api_endpoints/routers/<group>/` that reads that entry.
3. Register it in `main.py` with `app.include_router(...)`.

## License

See the repository `LICENSE`.

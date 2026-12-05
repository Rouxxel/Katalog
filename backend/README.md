# Katalog API

FastAPI backend for Katalog. It ships with Docker support, rate limiting, structured logging, RSA helpers and an optional Redis cache (disabled by default).

## Project Structure

```
backend/
  src/
    api_endpoints/
      root_endpoint.py          # GET /
      routers/
        system/health_router.py     # GET /api/health
        process/process_router.py   # POST /api/process, POST /api/process-file, GET /api/jobs/{job_id}/events
        library/library_router.py   # GET /api/library, GET /api/library/{card_id}
        audio/audio_router.py       # POST /api/transcribe, POST /api/library/{card_id}/narrate
    core_specs/
      configuration/            # config_file.json + config_loader.py
      data/                     # general_data.json + data_loader.py
    models/                     # Pydantic models (card_models.py)
    resources/
      cache/                    # Optional Redis cache (redis_client.py, redis_service.py)
      clients/                  # External service clients (ElevenLabs stub)
      extractors/               # Source extractors (YouTube stub)
      errors.py                 # ExtractionError, UpstreamError
      db/, mock_db_jsons/       # Reserved for the database and mock data
    utils/                      # Logger, limiter, validators, crypto and file helpers
  static/audio/                 # Cached narration audio, served at /static (git-ignored, created at startup)
  tests/                        # pytest suite
  main.py                       # Application entry point
  requirements.txt              # Python dependencies (UTF-8)
  start.sh / start.bat          # Dev setup and launch scripts
  DOCKERFILE, docker-compose.yml
  .env.example                  # Environment variable placeholders
```

Only `GET /api/health` is implemented. The other routes return `501 {"detail": "Not implemented"}` until they are filled in.

## Quick Start

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # Windows: copy .env.example .env
python main.py                    # or: uvicorn main:app --reload
```

- API: http://localhost:8000
- Swagger UI: http://localhost:8000/docs

### Docker

Run `docker-compose up --build` from the `backend/` folder.

## Configuration

- `.env` holds secrets and runtime settings. Copy `.env.example` to `.env` and fill in real values. Never commit `.env`.
- `src/core_specs/configuration/config_file.json` holds network, logging and per-endpoint rate limits.
- Redis is optional. Set `REDIS_ENABLED=true` (and the `REDIS_*` values) to enable it. When disabled, the cache helpers return `None` / `False`.

### Environment variables

Defined in `.env.example`. Real values only go in `.env`.

| Name | Purpose | Default | Required |
| --- | --- | --- | --- |
| `SERVER_PORT` | Port the server listens on | `8000` | No |
| `HOST` | Interface the server binds to | `0.0.0.0` | No |
| `RELOAD` | Auto-reload on code changes (development) | `false` | No |
| `WORKERS` | Number of server worker processes | `1` | No |
| `LOG_LEVEL` | Logging verbosity | `info` | No |
| `CORS_ORIGINS` | Comma-separated origins allowed by CORS | `http://localhost:5173` | No |
| `DATABASE_PATH` | SQLite database file, relative to `backend/` | `src/resources/db/katalog.db` | No |
| `REDIS_ENABLED` | Turn the optional Redis cache on | `false` | No |
| `REDIS_HOST` | Redis host | `localhost` | Only if Redis is enabled |
| `REDIS_PORT` | Redis port | `6379` | Only if Redis is enabled |
| `REDIS_PASSWORD` | Redis password | empty | No |
| `REDIS_DB` | Redis database index | `0` | No |
| `NEBIUS_API_KEY` | Nebius Token Factory API key (LLM) | empty | Yes, for processing |
| `NEBIUS_BASE_URL` | Nebius OpenAI-compatible endpoint | `https://api.tokenfactory.nebius.com/v1/` | No |
| `NEBIUS_MODEL` | Model used to generate cards | `meta-llama/Llama-3.3-70B-Instruct` | No |
| `TAVILY_API_KEY` | Tavily API key (web search and URL extraction) | empty | Yes, for verify mode and URL input |
| `ELEVENLABS_API_KEY` | ElevenLabs API key (transcription and narration) | empty | Yes, for voice and narration |
| `ELEVENLABS_VOICE_ID` | ElevenLabs voice used for narration | empty | Yes, for narration |
| `ELEVENLABS_TTS_MODEL` | ElevenLabs text-to-speech model | `eleven_multilingual_v2` | No |
| `ELEVENLABS_STT_MODEL` | ElevenLabs speech-to-text model | `scribe_v1` | No |
| `E_PRIVATE_KEY` | Private key for the crypto helpers | empty | No |
| `E_PRIVATE_PASSWORD` | Password for the private key | empty | No |
| `E_PUBLIC_KEY` | Public key for the crypto helpers | empty | No |
| `API_TITLE` | Title shown in the API docs | `Katalog API` | No |
| `API_VERSION` | API version shown in the docs | `1.0.0` | No |
| `API_DESCRIPTION` | Description shown in the API docs | `Katalog backend API` | No |

`GET /api/health` reports `nebius`, `tavily` and `elevenlabs` as `true` when the matching API key is non-empty.
## Library endpoints

- `GET /api/library` returns the stored cards, newest first. Optional query parameters: `mode` (`explain` or `verify`), `source_type` (`text`, `url`, `pdf`, `docx`, `youtube` or `voice`) and `q` (up to 200 characters, matched against title, summary and tags). Invalid values return 422.
- `GET /api/library/{card_id}` returns `{ "card": ..., "related_ids": [...] }` where `related_ids` lists up to 5 other cards that share a tag. An unknown id returns 404.
## Adding an endpoint

1. Add an entry under `endpoints` in `config_file.json` (prefix, tag, route, rate limit).
2. Create a router under `src/api_endpoints/routers/<group>/` that reads that entry.
3. Register it in `main.py` with `app.include_router(...)`.

## License

See the repository `LICENSE`.

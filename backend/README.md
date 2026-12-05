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

`GET /api/health` and the process endpoints below are implemented. The library and audio routes return `501 {"detail": "Not implemented"}` until they are filled in.

## Process endpoints

Processing runs as a background job. Submit a source, then follow the job's progress over Server-Sent Events.

| Method | Path | Request | Response |
| --- | --- | --- | --- |
| POST | `/api/process` | JSON `{ "mode": "explain" \| "verify", "source_type": "text" \| "url" \| "youtube" \| "voice", "content": string }` | `202 { "job_id": string }` |
| POST | `/api/process-file` | multipart `file` (`.pdf` or `.docx`, max 10 MB) and `mode` | `202 { "job_id": string }` |
| GET | `/api/jobs/{job_id}/events` | none | `text/event-stream` |

Errors are JSON `{ "detail": string }`: `400` (empty content, invalid `mode` or `source_type`, empty file), `404` (unknown or expired job), `413` (file over 10 MB), `415` (unsupported file type, including `.doc`), `429` (rate limit), `503` (`NEBIUS_API_KEY` or `TAVILY_API_KEY` is missing). Validation happens before a job is created. YouTube input currently ends in an `error` event because transcript extraction is not available yet.

### Event stream

Each event has an `event:` name and one JSON object in `data:`. Events of a finished job are replayed to late subscribers, and the stream closes after `done` or `error`. Jobs expire after 15 minutes.

```
event: step
data: {"index": 1, "total": 4, "key": "reading_source", "label": "Reading source"}

event: done
data: {"card": { ...LibraryCard... }}
```

- `step`: `index`, `total`, `key`, `label`. Explain mode has 4 steps (`reading_source`, `consulting_archives`, `drafting_specimen`, `binding_card`). Verify mode has 5 (`reading_source`, `extracting_claims`, `consulting_archives`, `weighing_evidence`, `binding_card`).
- `done`: the stored card, `{ "card": LibraryCard }`.
- `error`: `{ "message": string }` with a readable message. The card is not stored.

## Seed data

On startup, if the library has no cards, the server loads the cards in `src/resources/seed/seed_cards.json`. Existing libraries are never changed, and invalid entries are skipped with a warning.

To regenerate the file from the live pipelines (4 cards: two explanations and two fact-checks), set `NEBIUS_API_KEY` and `TAVILY_API_KEY` in `.env` and run from `backend/`:

```bash
python scripts/generate_seed.py
```

This calls the live services, so it uses API credits.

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
| `NEBIUS_MODEL` | Model used to generate cards | `Qwen/Qwen3-30B-A3B-Instruct-2507` | No |
| `NEBIUS_MAX_TOKENS` | Output token limit per model answer (doubled once if an answer is cut off) | `4096` | No |
| `TAVILY_API_KEY` | Tavily API key (web search and URL extraction) | empty | Yes, for verify mode and URL input |
| `ELEVENLABS_API_KEY` | ElevenLabs API key (transcription and narration) | empty | Yes, for voice and narration |
| `ELEVENLABS_VOICE_ID` | ElevenLabs voice used for narration | `JBFqnCBsd6RMkjVDRZzb` | Yes, for narration |
| `ELEVENLABS_TTS_MODEL` | ElevenLabs text-to-speech model | `eleven_multilingual_v2` | No |
| `ELEVENLABS_STT_MODEL` | ElevenLabs speech-to-text model | `scribe_v1` | No |
| `E_PRIVATE_KEY` | Private key for the crypto helpers | empty | No |
| `E_PRIVATE_PASSWORD` | Password for the private key | empty | No |
| `E_PUBLIC_KEY` | Public key for the crypto helpers | empty | No |
| `API_TITLE` | Title shown in the API docs | `Katalog API` | No |
| `API_VERSION` | API version shown in the docs | `1.0.0` | No |
| `API_DESCRIPTION` | Description shown in the API docs | `Katalog backend API` | No |

`GET /api/health` reports `nebius`, `tavily` and `elevenlabs` as `true` when the matching API key is non-empty.

**Model and voice notes.** `openai/gpt-oss-120b` is a stronger, slower alternative for `NEBIUS_MODEL`. The default voice `JBFqnCBsd6RMkjVDRZzb` is a premade ElevenLabs voice that works on free plans. Voices from the ElevenLabs library need a paid plan and return a 402 error on a free plan.
## Library endpoints

- `GET /api/library` returns the stored cards, newest first. Optional query parameters: `mode` (`explain` or `verify`), `source_type` (`text`, `url`, `pdf`, `docx`, `youtube` or `voice`) and `q` (up to 200 characters, matched against title, summary and tags). Invalid values return 422.
- `GET /api/library/{card_id}` returns `{ "card": ..., "related_ids": [...] }` where `related_ids` lists up to 5 other cards that share a tag. An unknown id returns 404.
## Adding an endpoint

1. Add an entry under `endpoints` in `config_file.json` (prefix, tag, route, rate limit).
2. Create a router under `src/api_endpoints/routers/<group>/` that reads that entry.
3. Register it in `main.py` with `app.include_router(...)`.

## License

See the repository `LICENSE`.

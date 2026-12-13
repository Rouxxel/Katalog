# Katalog backend

FastAPI service that reads a source (text, article link, PDF, DOCX, YouTube video or transcribed voice), researches it with Nebius and the selected search provider, publishes the result in a shared Postgres library and streams progress over server-sent events. It also transcribes recordings and narrates cards with ElevenLabs. The endpoints are listed in [../documentation/API.md](../documentation/API.md) and the design in [../documentation/ARCHITECTURE.md](../documentation/ARCHITECTURE.md).

## Project structure

```
backend/
  main.py                       # Application entry point (app, CORS, static files, routers, startup seeding)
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
    models/                     # Pydantic card models (card_models.py)
    resources/
      cache/                    # Optional Redis cache (redis_client.py, redis_service.py)
      clients/                  # nebius_client.py, tavily_client.py, elevenlabs_client.py
      db/                       # SQLite and Postgres repositories
      extractors/               # text, url, youtube, pdf and docx extractors
      jobs/                     # In-memory job manager and event stream formatting
      pipelines/                # pipeline_runner, explain_pipeline, verify_pipeline, prompts, verdict_guard
      seed/                     # seed_cards.json and seed_loader.py
      errors.py                 # ExtractionError, UpstreamError
    utils/                      # Logger, rate limiter, validators, crypto and file helpers
  scripts/generate_seed.py      # Builds seed_cards.json from the live pipelines
  static/audio/                 # Cached narration audio, served at /static (git-ignored, created at startup)
  tests/                        # pytest suite
  requirements.txt              # Runtime dependencies
  requirements-dev.txt          # Test and lint tools
  start.sh / start.bat          # Setup and launch scripts
  DOCKERFILE, docker-compose.yml
  .env.example                  # Environment variable placeholders
```

## Quick start

Python 3.12 is required.

```bash
cd backend
python -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env              # Windows: copy .env.example .env
python main.py
```

- API: http://localhost:8000
- Swagger UI: http://localhost:8000/docs

### Docker

Run `docker-compose up --build` from the `backend/` folder.

## Supabase Postgres

1. Create a database in Supabase. Use the direct connection or the session pooler for a long-running Render process, with TLS. Copy the connection URI with an owner role into `MIGRATION_DATABASE_URL` on the migration machine. The web service uses `DATABASE_URL`. [Supabase connection options](https://supabase.com/docs/guides/database/connecting-to-postgres).
2. From `backend/` with its dependencies installed, run `python -m scripts.migrate apply`. The runner locates SQL in the repository-root `migrations/`, applies it in filename order inside a transaction, and checks recorded checksums on reruns. Run this on existing installations before upgrading the API. `0002_research_depth.sql` adds the depth column and sets pre-existing books to `standard`.
3. The migration creates the private `katalog` schema and the `katalog_app` **NOLOGIN** group. Provision a separate login with a generated password through your database administration tooling. Grant it membership using `GRANT katalog_app TO your_runtime_login` as the database administrator. Use that login's TLS connection URI for Render's `DATABASE_URL`. Keep the migration credential on the migration runner.
4. If you have an older SQLite library, preview its sanitized records locally. Import only explicitly reviewed IDs before the first API startup to preserve catalogue numbers. An ID or number collision rolls back the import; repeating an identical import leaves it unchanged.

```sh
python -m scripts.migrate preview /path/to/library.db
python -m scripts.migrate import /path/to/library.db --id REVIEWED_UUID
```

The server seeds four public sample books. The release keeps generated outputs and parent/result links. Prompts, uploads, original filenames, transcripts and user identities are outside the library schema. Checked inputs and generated text that trigger the publication filter are rejected. Providers receive the data needed to perform their configured operations. Check hosting and provider logging/retention separately.

## Research providers

Standard uses Tavily and can reuse an equivalent published Standard book. Scholarly searches OpenAlex for abstracts on the extracted topic or each individual claim. It deduplicates records by DOI or canonical URL and skips missing abstracts, retractions and withdrawals. Model prompts identify the available evidence as abstract excerpts. Each verification verdict requires a citation retrieved for that claim. OpenAlex outages surface as job errors and the reader can choose Standard explicitly.

## Sources that cannot be read directly

- **Article links.** The server never fetches a link itself. Tavily reads the page. When Tavily cannot read it (some sites block automated readers), the extractor searches Tavily for the words in the link's path, limited to the link's own site, and uses the title and excerpt of the matching result. The published card uses the generic `Web page` label. With no matching result the job fails with "This site does not allow automatic reading. Paste the text of the page instead."
- **YouTube videos.** The transcript is used when the video has one. Without a transcript, the video title and channel from YouTube's oEmbed endpoint become the source text, so the pipeline researches the topic. The published card uses the generic `YouTube video` label. If the title cannot be read either, the job fails with "No transcript is available for this video."

## Logging

Uvicorn access logging is disabled by the application startup options. The request limiter derives a short-lived process-local keyed digest of the client address. The public database contains no contributor identity or search-history table.

Log records go to the terminal where the backend runs and to a file in `backend/logs/`. The level comes from `logging.logging_level` in `config_file.json`. Each record is one line of `key=value` fields, so it can be searched with grep:

```
ERROR | job_failed job_id=51a0... mode=explain source_type=text step=reading_source service=nebius error=NotFoundError status=404 model=wrong/model-name seconds=0.60
ERROR | upstream_failure service=nebius action=chat attempt=1/2 outcome=gave_up error=NotFoundError status=404 model=wrong/model-name
INFO  | job_started job_id=51a0... mode=explain source_type=text
INFO  | job_finished job_id=51a0... mode=explain source_type=text seconds=17.40
```

- `job_started` and `job_finished` (INFO) bracket every job. A failed job writes one `job_failed` line (ERROR) with the job id, mode, source type, the step that was running, the service (`nebius`, `tavily`, `openalex`, `elevenlabs`, `extractor` or `internal`), the exception type, the HTTP status when there is one, and the Nebius model for Nebius failures.
- The service clients also log where a failure happens: `upstream_failure` at WARNING for a retry and ERROR when giving up. The audio routes log `request_failed` when ElevenLabs fails. A Tavily page read that returns no content (`error=NoContent`) is logged at WARNING, because the article extractor then falls back to search excerpts.
- Request and response bodies, source text, API keys and the `Authorization` header are never logged.
- A wrong `NEBIUS_MODEL` shows up as `The nebius model "..." was not found. Check NEBIUS_MODEL.` in the job error and in the log. A rejected key names the variable (`NEBIUS_API_KEY`, `TAVILY_API_KEY` or `ELEVENLABS_API_KEY`) and never the key.

## Configuration

- `.env` holds secrets and runtime settings. Copy `.env.example` to `.env` and fill in real values. Never commit `.env`.
- `src/core_specs/configuration/config_file.json` holds the settings that are not secrets. Its top-level keys:
  - `defaults`: path of the general data file.
  - `logging`: log level, log folder and file name.
  - `email_validation`: allowed providers and top-level domains for the validator helper.
  - `network`: Uvicorn app reference, port, host, reload, workers and proxy headers.
  - `settings`: static folder and route, audio sub-folder, default CORS origin, `max_source_chars` (12,000), `max_upload_bytes` and `max_audio_bytes` (10 MB), `job_expiry_minutes` (15) and the allowed upload and audio extensions.
  - `endpoints`: one entry per route with its prefix, tag, route path and rate limit (`request_limit` per `unit_of_time_for_limit`).
- Redis is optional. Set `REDIS_ENABLED=true` (and the `REDIS_*` values) to enable it. When disabled, the cache helpers return `None` / `False`.

### Environment variables

Defined in `.env.example`. Real values only go in `.env`.

| Name | Purpose | Default | Required |
| --- | --- | --- | --- |
| `SERVER_PORT` | Host port used by `docker-compose.yml` and `start.sh` (`python main.py` uses `network.server_port` in `config_file.json`) | `8000` | No |
| `HOST` | Reserved; `python main.py` binds to `network.host` in `config_file.json` | `0.0.0.0` | No |
| `RELOAD` | Reserved; auto-reload is set by `network.reload` in `config_file.json` | `false` | No |
| `WORKERS` | Reserved; worker count is set by `network.workers` in `config_file.json` | `1` | No |
| `LOG_LEVEL` | Reserved; the log level is set by `logging.logging_level` in `config_file.json` | `info` | No |
| `CORS_ORIGINS` | Comma-separated origins allowed by CORS (set it to the frontend domain when hosted) | `http://localhost:5173` | No |
| `CORS_ORIGIN_REGEX` | Optional regular expression for extra allowed origins, for example `https://katalog-.*\.vercel\.app` for preview deployments | empty | No |
| `PORT` | Port the server binds to. Hosts such as Render set it. When set, it overrides `network.server_port` | not set | No |
| `DATABASE_URL` | Remote TLS URI for the application login | unset | Required on Render |
| `MIGRATION_DATABASE_URL` | Owner URI for the migration CLI | unset | Migration/import only |
| `TEST_DATABASE_URL` | Separate disposable Postgres database for integration tests | unset | Postgres test suite |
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
| `TAVILY_API_KEY` | Tavily API key | empty | Standard research and article URL extraction |
| `OPENALEX_API_KEY` | OpenAlex API key, backend only | empty | Scholarly research |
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

`GET /api/health` reports `nebius`, `tavily` and `elevenlabs` as `true` when the matching API key is non-empty. Fresh research requires Nebius plus the selected search provider. Scholarly submissions of article URLs also require Tavily to read the submitted page. A missing required key returns HTTP 503. Configure `OPENALEX_API_KEY` in the Render backend environment to enable Scholarly.

### Hosting

- **Port.** `python main.py` binds to `0.0.0.0` and to the `PORT` variable when it is set (Render sets it). Without `PORT` it uses `network.server_port` from `config_file.json`.
- **Client address.** Uvicorn trusts forwarded headers from any proxy (`forwarded_allow_ips="*"`), so the rate limiter counts requests per real client IP instead of the address of the host's proxy.
- **CORS.** `CORS_ORIGINS` lists exact origins. `CORS_ORIGIN_REGEX` adds a pattern, for example `https://katalog-.*\.vercel\.app` for preview deployments. An origin is allowed when it matches either one.
- **Blueprint.** `render.yaml` at the repository root describes the Render web service. See the Deployment section of the [root README](../README.md#deployment).

**Model and voice notes.** `openai/gpt-oss-120b` is a stronger, slower alternative for `NEBIUS_MODEL`. The default voice `JBFqnCBsd6RMkjVDRZzb` is a premade ElevenLabs voice that works on free plans. Voices from the ElevenLabs library need a paid plan and return a 402 error on a free plan, which the narrate endpoint reports as 502.

## Tests and lint

Run from `backend/` with the virtual environment active:

```bash
python -m ruff check .
python -m pytest
python -m pytest --cov=src --cov-report=term-missing   # with coverage
```

The research-provider clients are mocked in tests. To exercise migrations, restricted-role access and concurrent persistence, export `TEST_DATABASE_URL` for a local disposable database whose name ends with `_test`. Give the test owner permission to create temporary test databases and the migration role. From `backend/`, run `python -m pytest tests/test_postgres_library.py`. CI supplies an isolated PostgreSQL service.

## Adding an endpoint

1. Add an entry under `endpoints` in `config_file.json` (prefix, tag, route, rate limit).
2. Create a router under `src/api_endpoints/routers/<group>/` that reads that entry and applies the rate limit with the shared limiter.
3. Register it in `main.py` with `app.include_router(...)`.
4. Add tests under `tests/` and document the route in `../documentation/API.md`.

## Seed data

In Postgres mode the service recognizes matching imported samples and fills missing samples. With local SQLite, on startup, if the library has no cards, the server loads the cards in `src/resources/seed/seed_cards.json`. The library therefore starts with 4 sample specimens (two explanations and two fact-checks) when that file contains them. The SQLite loader skips a populated local library.

To regenerate the file from the live pipelines, set `NEBIUS_API_KEY` and `TAVILY_API_KEY` in `.env` and run from `backend/`:

```bash
python scripts/generate_seed.py
```

This calls the live services, so it uses API credits.

## License

See the repository [LICENSE](../LICENSE).

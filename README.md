# Katalog

**A personal library where every explanation and every fact-check comes with its sources.**

Katalog turns what you read, watch and wonder about into a library of specimen cards. Give it a concept, a claim, an article link, a PDF or Word document, a YouTube video or a spoken question. In **Explain** mode it searches the live web and writes a cited explanation. In **Verify** mode it extracts the claims, looks for evidence and gives each claim a verdict that is backed by real sources. Every result is saved as a card you can search, filter, reopen and listen to.

## Screenshots

The library starts with 4 sample specimens (two explanations and two fact-checks), so every screen below can be explored right after the first start.

![The library: a grid of four sample specimen cards with call numbers, tags, verdict stamps and a "Listen to Archivist" pill](documentation/screenshots/01-library.png)

*The library: sample specimen cards with call numbers, tags, verdict stamps and a narration pill.*

![The intake desk in Explain mode with a question typed into the text box](documentation/screenshots/02-intake-explain.png)

*The intake desk in Explain mode.*

![The intake desk in Verify mode with a claim typed into the text box](documentation/screenshots/03-intake-verify.png)

*The intake desk in Verify mode.*

![The progress view during a Verify job, with two steps done and "Consulting the archives" as the current step](documentation/screenshots/04-progress.png)

*Live progress while a Verify job runs: two steps done, the third in progress.*

![An open Explain specimen sheet with a mental model, a deep dive and numbered citation badges](documentation/screenshots/05-explain-sheet.png)

*An Explain specimen sheet with a mental model, a deep dive and numbered citations.*

![An open Verify specimen sheet with an overall verdict stamp and a claim audit with citation badges](documentation/screenshots/06-verify-sheet.png)

*A Verify specimen sheet with the overall verdict stamp and a claim audit.*

![The microphone button in the intake desk and the narration pills on the cards below it](documentation/screenshots/07-audio-and-mic.png)

*The microphone button for voice input and the narration pill on each card.*

## Features

- **Two modes.** Explain builds a cited explanation (mental model, deep dive, nuances and misconceptions, a curiosity prompt). Verify fact-checks up to 5 claims and gives an overall verdict.
- **Many kinds of input.** Pasted text (up to 6,000 characters in the intake desk), web article links, PDF and DOCX uploads (up to 10 MB), YouTube links (transcript is read) and voice (record a question with the microphone button; the transcript fills the text box and is submitted as voice input).
- **Evidence you can check.** Sources come from Tavily web search. Verdicts without a real citation are downgraded to `UNVERIFIED` by a guard in code, not by the model.
- **Live progress.** A step by step progress view follows each job over a server-sent event stream.
- **Library.** Cards are stored in SQLite with a call number, tags and related cards. Filter by mode and source type, or search title, summary and tags. A new library starts with 4 sample specimens loaded from `backend/src/resources/seed/seed_cards.json`.
- **Narration.** Any card can be read aloud with ElevenLabs. The audio is cached, so each card is synthesized once.

## How it works

```mermaid
flowchart TD
    A["Source: text, URL, PDF, DOCX, YouTube, voice"] --> B{"Voice?"}
    B -- yes --> V["ElevenLabs speech to text"]
    V --> C
    B -- no --> C["Intake and validation"]
    C --> D["Extraction: read text from the source"]
    D --> M{"Mode"}
    M -- Explain --> E1["LLM: find the topic and search queries"]
    E1 --> E2["Tavily search"]
    E2 --> E3["LLM: write the cited explanation"]
    M -- Verify --> F1["LLM: extract the claims"]
    F1 --> F2["Tavily search per claim"]
    F2 --> F3["LLM: judge each claim"]
    F3 --> F4["Verdict guard"]
    E3 --> G["Saved card"]
    F4 --> G
    G --> H["Library"]
    H --> N["Narration: ElevenLabs text to speech"]
    N --> H
```

The backend runs each submission as a background job and streams its progress to the browser. See [documentation/ARCHITECTURE.md](documentation/ARCHITECTURE.md) for the diagrams and design decisions, and [documentation/API.md](documentation/API.md) for the endpoints.

## Tech stack

| Area | Technology |
| --- | --- |
| Backend | Python 3.12, FastAPI, Uvicorn, Pydantic, SlowAPI rate limiting |
| Storage | SQLite (built in), optional Redis cache (off by default) |
| Language model | Nebius Token Factory (OpenAI-compatible API) |
| Web search and URL reading | Tavily |
| Speech | ElevenLabs (speech to text and text to speech) |
| Frontend | React 18, TypeScript, Vite 7, Tailwind CSS 4 |
| Tests | pytest, Ruff, Vitest, ESLint |

## Repository layout

```
.
├── backend/                 FastAPI application
│   ├── main.py              Entry point
│   ├── src/
│   │   ├── api_endpoints/   Routers: system, process, library, audio
│   │   ├── core_specs/      Configuration and data loaders
│   │   ├── models/          Pydantic card models
│   │   ├── resources/       Clients, extractors, pipelines, jobs, database, seed data
│   │   └── utils/           Logger, rate limiter, validators, helpers
│   ├── tests/               pytest suite
│   └── scripts/             Seed generation script
├── frontend/                React single-page app
│   └── src/                 api, components, hooks, lib
├── documentation/           Architecture, API reference, product and design notes
└── .github/                 Continuous integration
```

## Prerequisites

- Python 3.12
- Node.js 22
- API keys for the services you want to use (see [Configuration](#configuration))

## Setup and run

### Backend

From the repository root (Windows commands in comments):

```bash
cd backend
python -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env              # Windows: copy .env.example .env
python main.py
```

The API listens on http://localhost:8000 and the interactive docs are at http://localhost:8000/docs.

### Frontend

In a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. The dev server proxies `/api` and `/static` to the backend on port 8000.

### Configuration

Edit `backend/.env` after copying it from `backend/.env.example`. Never commit `.env`. The keys you need:

| Key | Where to get it | Needed for |
| --- | --- | --- |
| `NEBIUS_API_KEY` | Nebius Token Factory console | Every Explain and Verify job |
| `TAVILY_API_KEY` | https://app.tavily.com | Web search (both modes) and article links |
| `ELEVENLABS_API_KEY` | https://elevenlabs.io (profile, API keys) | Voice input and narration |

The full list of settings, with defaults, is in [backend/README.md](backend/README.md#environment-variables). The library, search and health endpoints work without any key.

**Model and voice notes.**

- `NEBIUS_MODEL` defaults to `Qwen/Qwen3-30B-A3B-Instruct-2507`. `openai/gpt-oss-120b` is a slower alternative. Use a model that your Nebius account can access.
- `ELEVENLABS_VOICE_ID` must be a voice you can use on your ElevenLabs plan. The default, `JBFqnCBsd6RMkjVDRZzb`, is a premade voice that works on free plans.

### Docker (backend)

From `backend/`, run `docker-compose up --build`.

## Deployment

The backend runs on [Render](https://render.com) and the frontend on [Vercel](https://vercel.com). Both have free tiers.

### Backend on Render

1. In Render, choose **New, Blueprint** and select this repository. Render reads `render.yaml` and creates the `katalog-api` web service (Python, root directory `backend`, health check `/api/health`).
2. Enter the values Render asks for (the table below). Secrets are never stored in `render.yaml`.
3. After the first deploy, open `https://<your-service>.onrender.com/api/health` to confirm the API is up and which services have keys.

| Variable | Value | Required |
| --- | --- | --- |
| `NEBIUS_API_KEY` | Nebius Token Factory key | Yes, for Explain and Verify |
| `TAVILY_API_KEY` | Tavily key | Yes, for Explain and Verify |
| `ELEVENLABS_API_KEY` | ElevenLabs key | For voice input and narration |
| `CORS_ORIGINS` | The Vercel domain, for example `https://katalog.vercel.app` (comma separated for several) | Yes |
| `CORS_ORIGIN_REGEX` | Optional pattern for extra origins, for example `https://katalog-.*\.vercel\.app` for preview deployments | No |
| `NEBIUS_MODEL` | Preset to `Qwen/Qwen3-30B-A3B-Instruct-2507` | No |
| `ELEVENLABS_VOICE_ID` | Preset to the premade voice `JBFqnCBsd6RMkjVDRZzb` | No |
| `REDIS_ENABLED` | Preset to `false` | No |
| `PORT` | Set by Render. The server binds to it | Automatic |

### Frontend on Vercel

1. In Vercel, import this repository and set the **Root Directory** to `frontend`. The Vite preset is detected (build command `npm run build`, output `dist`).
2. Add the environment variable below, then deploy. `frontend/vercel.json` rewrites every path to `index.html`, so links to a card or page work after a reload.
3. Copy the Vercel domain into `CORS_ORIGINS` on Render and redeploy the backend.

| Variable | Value |
| --- | --- |
| `VITE_API_BASE_URL` | The Render URL, for example `https://katalog-api.onrender.com` (no trailing slash) |

### Free-tier limits

- A free Render service sleeps after a period without traffic. The first request after that takes about a minute while it wakes up.
- The disk is wiped on every restart and deploy. The library goes back to the 4 sample cards and narration audio is generated again on demand.
- Requests are rate limited per client IP. Behind Render's proxy the server uses the forwarded client address, so visitors do not share one limit.

## Tests and lint

```bash
# Backend, from backend/
python -m ruff check .
python -m pytest

# Frontend, from frontend/
npm run lint
npm test
npm run build
```

The tests use mocks, so they need no API keys and make no network calls to the external services.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `503 Processing is unavailable` | `NEBIUS_API_KEY` or `TAVILY_API_KEY` is empty in `backend/.env`. Set both and restart the backend. |
| `503 Audio is unavailable` | `ELEVENLABS_API_KEY` is empty. Voice input and narration need it. |
| `.doc` file is rejected (415) | Only `.pdf` and `.docx` are supported. Save the document as DOCX. |
| "No transcript is available for this video" | The video has no captions, or captions are disabled. Try another video. |
| "Links to IP addresses are not supported" | Use a domain name in article links. Addresses on this machine are also refused. |
| Narration returns `502` and the log shows a 402 from ElevenLabs | The configured `ELEVENLABS_VOICE_ID` is not available on your plan. Use `JBFqnCBsd6RMkjVDRZzb`. |
| The browser shows "Could not reach the server" | The backend is not running on port 8000. Start it and reload. |
| `429` responses | The per-endpoint rate limit was hit. Wait a minute and retry. |

## Documentation

- [Architecture and design decisions](documentation/ARCHITECTURE.md)
- [API reference](documentation/API.md)
- [Product requirements](documentation/PRD.md)
- [Design system](documentation/AESTHETIC.md)
- [Backend guide](backend/README.md)
- [Frontend guide](frontend/README.md)

## License

Released under the [MIT License](LICENSE).

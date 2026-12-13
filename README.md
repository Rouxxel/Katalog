# Katalog

**A shared library where every explanation and every fact-check comes with its sources.**

Katalog turns what you read, watch and wonder about into a library of specimen cards. Give it a concept, a claim, an article link, a PDF or Word document, a YouTube video or a spoken question. In **Explain** mode it researches the topic and writes a cited explanation. In **Verify** mode it extracts the claims, looks for evidence and gives each claim a verdict that is backed by real sources. Published books are visible to every reader. Open one to read its sources, listen or ask a follow-up. Never submit personal information about yourself or anyone else.

## Screenshots

The scholarly examples below use the local demo fixture. Its paper title, DOI and citation details are illustrative.

The scholarly references shown here use a local example study to illustrate the citation fields.

The images below show the website and unpacked Chrome extension with public sample data. The PDF pages come from the reader's export of an expanded book.

![Katalog landing page](documentation/screenshots/00-landing.png)

![Public bookcase with a selected cover](documentation/screenshots/01-library.png)

![Follow up inside the book, with its privacy hint and research depth selector](documentation/screenshots/10-followup.png)

| Website | Reader and export | Chrome side panel |
| --- | --- | --- |
| [Explain intake](documentation/screenshots/02-intake-explain.png) | [Explanation about assessing skills](documentation/screenshots/05-explain-sheet.png) | [Compact intake](documentation/screenshots/12-sidepanel-intake.png) |
| [Verify intake](documentation/screenshots/03-intake-verify.png) | [Great Wall fact-check](documentation/screenshots/06-verify-sheet.png) | [Book result](documentation/screenshots/13-sidepanel-result.png) |
| [Job progress](documentation/screenshots/04-progress.png) | [Expanded answer](documentation/screenshots/11-expanded-answer.png) | [Follow-up form](documentation/screenshots/14-sidepanel-followup.png) |
| [Voice and link input](documentation/screenshots/07-audio-and-mic.png) | [Final references](documentation/screenshots/12-final-references.png) | |
| [Image input](documentation/screenshots/08-image-input.png) | [Exported book](documentation/screenshots/09-pdf-export.png) · [Exported references](documentation/screenshots/15-pdf-references.png) | |

## Features

- **Two modes.** Explain builds a cited explanation (mental model, deep dive, nuances and misconceptions, a curiosity prompt). Verify fact-checks up to 5 claims and gives an overall verdict.
- **Many kinds of input.** Pasted text (up to 6,000 characters in the intake desk), web article links, PDF and DOCX uploads (up to 10 MB), YouTube links (transcript is read) and voice (record a question with the microphone button; the transcript fills the text box and is submitted as voice input).
- **Evidence you can check.** Choose **Standard** (the default) for general questions and **Scholarly** for questions that need research literature. Standard searches the web with Tavily. Scholarly searches OpenAlex for relevant abstracts. Both options work with Explain, Verify and follow-ups on the website and in Chrome.
- **Live progress.** A step by step progress view follows each job over a server-sent event stream.
- **Library.** Supabase Postgres stores published cards with a call number, tags and related cards. Filter by mode and source type, or search title, summary and tags. A new library starts with 4 sample specimens loaded from `backend/src/resources/seed/seed_cards.json`.
- **Narration.** Any card can be read aloud with ElevenLabs. The API serves cached narration or regenerates it when Render loses the audio file.

- **Follow up.** From a book's contents, open **Follow up** to ask an independent question. Other readers see the published answer under the book and in the catalogue. If the topic changes, choose **Revise question** or **Start a new book**. Starting a book carries the draft to intake for explicit submission.
- **Reuse.** In Standard, an equivalent, current result opens with its original publication date. Scholarly runs a fresh literature search. The reader and PDF put references after the displayed answers.
- **Chrome side panel.** Enter a source and read or expand the result beside the current tab. The full catalogue is available on the website. [Build and install the extension](sidepanel_template/README.md).

### Reading scholarly evidence

For a question such as "How do researchers measure uncertainty in climate projections?", select **Scholarly** in **Research depth**. Results favor relevant abstracts, prefer published work when relevance is equal, and exclude retracted or withdrawn records. The final Sources pages and PDF show the available year, venue, publication type and DOI. **Abstract-only evidence** means Katalog used an excerpt of the abstract. A preprint can appear and its findings may change. Inclusion in OpenAlex does not establish peer review.

Verify marks a claim `UNVERIFIED` when it lacks supporting evidence for a verdict. If Explain cannot find usable evidence, refine the question or select Standard to start a web search.

## How it works

```mermaid
flowchart TD
    A["Source: text, URL, PDF, DOCX, YouTube, voice"] --> B{"Voice?"}
    B -- yes --> V["ElevenLabs speech to text"]
    V --> C
    B -- no --> C["Intake and validation"]
    C --> R{"Standard with equivalent published book?"}
    R -- yes --> H
    R -- no --> D["Extraction: read text from the source"]
    D --> M{"Mode"}
    M -- Explain --> E1["LLM: find the topic and search queries"]
    E1 --> E2["Search Tavily or OpenAlex by research depth"]
    E2 --> E3["LLM: write the cited explanation"]
    M -- Verify --> F1["LLM: extract the claims"]
    F1 --> F2["Search the selected provider for each claim"]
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
| Storage | Supabase Postgres with Psycopg 3; local SQLite fallback; optional Redis |
| Language model | Nebius Token Factory (OpenAI-compatible API) |
| Standard web search and URL reading | Tavily |
| Scholarly literature discovery | OpenAlex Works |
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
│   └── scripts/             Migration, import and seed scripts
├── frontend/                React single-page app
│   └── src/                 api, components, hooks, lib
├── migrations/              Versioned Postgres SQL
├── sidepanel_template/       Chrome extension shell and packaged output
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

Open http://localhost:5173. The dev server proxies `/api`, `/static` and `/health` to the backend on port 8000.

### Configuration

Edit `backend/.env` after copying it from `backend/.env.example`. Never commit `.env`. The keys you need:

| Key | Where to get it | Needed for |
| --- | --- | --- |
| `NEBIUS_API_KEY` | Nebius Token Factory console | Fresh research and model-assisted comparisons |
| `TAVILY_API_KEY` | https://app.tavily.com | Standard research and article links |
| `OPENALEX_API_KEY` | OpenAlex account | Scholarly research in Explain and Verify |
| `ELEVENLABS_API_KEY` | https://elevenlabs.io (profile, API keys) | Voice input and narration |

The full list of settings, with defaults, is in [backend/README.md](backend/README.md#environment-variables). Reading books requires no research-provider keys.

**Model and voice notes.**

- `NEBIUS_MODEL` defaults to `Qwen/Qwen3-30B-A3B-Instruct-2507`. `openai/gpt-oss-120b` is a slower alternative. Use a model that your Nebius account can access.
- `ELEVENLABS_VOICE_ID` must be a voice you can use on your ElevenLabs plan. The default, `JBFqnCBsd6RMkjVDRZzb`, is a premade voice that works on free plans.

### Docker (backend)

From `backend/`, run `docker-compose up --build`.

## Deployment

The backend runs on [Render](https://render.com) and the frontend on [Vercel](https://vercel.com). Both have free tiers.

### Database on Supabase

Provision a Supabase Postgres database and apply the repository's SQL before the first Render startup. For an existing installation, apply pending migrations before updating the backend. Migration 0002 records research depth and gives existing books the Standard default. The migration tool uses an owner credential on your workstation or release runner. Render receives a separate restricted login. To include approved older local books, preview and import them before the API seeds its four public samples. [Database setup and migration commands](backend/README.md#supabase-postgres).

### Backend on Render

1. In Render, choose **New, Blueprint** and select this repository. Render reads `render.yaml` and creates the `katalog-api` web service (Python, root directory `backend`, health check `/api/health`).
2. For a manually configured Render service, set **Environment → `PYTHON_VERSION=3.12.8`** before building. The blueprint also pins this version. Enter the values Render asks for (the table below). Secrets are never stored in `render.yaml`.
3. After the first deploy, open `https://<your-service>.onrender.com/api/health` to confirm the API is up and which services have keys.

| Variable | Value | Required |
| --- | --- | --- |
| `DATABASE_URL` | TLS Postgres URI for the restricted runtime login | Yes |
| `NEBIUS_API_KEY` | Nebius Token Factory key | Yes, for Explain and Verify |
| `TAVILY_API_KEY` | Tavily key | For Standard research and article links |
| `OPENALEX_API_KEY` | OpenAlex key | For Scholarly research |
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
3. For the extension, add its installed Chrome origin as described in the [extension guide](sidepanel_template/README.md). Copy the Vercel domain into `CORS_ORIGINS` on Render and redeploy the backend.

| Variable | Value |
| --- | --- |
| `VITE_API_BASE_URL` | The Render URL, for example `https://katalog-api.onrender.com` (no trailing slash) |
| `VITE_BACKEND_KEEPALIVE` | Set `true` to ping immediately and every three minutes while a website tab is open. The default is `false`. Rebuild after changing it. |

### Free-tier limits

- A free Render service sleeps after a period without traffic. The first request after that takes about a minute while it wakes up.
- Postgres keeps published outputs across Render restarts. Temporary files and cached narration can disappear. Opening a book and requesting playback can regenerate its audio.
- Browser suspension can delay health requests. Closing the page ends its timer. Awake time consumes the Render workspace's free instance-hour allowance. [Render Free](https://render.com/docs/free).

**Hosted smoke check.** Visit `/health` and `/api/health` on Render, open the Vercel site, submit a public sample and reopen its book URL in another browser. Add a follow-up, inspect the final Sources pages and export the PDF. With the website flag enabled, check the Network tab for `/health` on load and after three minutes. Check CORS from both the Vercel and installed extension origins.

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
| Render selected Python 3.14 and failed building `pydantic-core` | The pinned dependency lacks a `cp314` Linux wheel. Set `PYTHON_VERSION=3.12.8` in the Render service environment, then choose **Manual Deploy → Clear build cache & deploy**. |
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

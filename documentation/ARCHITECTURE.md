# Architecture

Katalog is a React single-page app in front of a FastAPI backend. The backend reads a source, asks a language model and a search service to do the research, publishes the result through FastAPI to Supabase Postgres and streams progress back to the browser.

## 1. System context

```mermaid
flowchart LR
    U["User in the browser"] --> FE["React app (Vite, port 5173)"]
    FE -- "/api and /static" --> BE["FastAPI backend (port 8000)"]
    BE --> DB[("Supabase Postgres")]
    PANEL["Chrome side panel"] --> BE
    BE -- "chat completions" --> NB["Nebius Token Factory"]
    BE -- "Standard search and URL extraction" --> TV["Tavily"]
    BE -- "Scholarly literature search" --> OA["OpenAlex Works"]
    BE -- "speech to text, text to speech" --> EL["ElevenLabs"]
    BE -. "optional cache" .-> RD[("Redis, off by default")]
```

The browser only talks to the backend. All third-party keys stay on the server. During development the Vite dev server proxies `/api` and `/static` to the backend, so the app uses same-origin URLs.

## 2. Jobs and the event stream

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as Backend API
    participant J as Job manager
    participant P as Pipeline runner
    B->>A: POST /api/process (mode, source_type, content)
    A->>A: Validate input and check API keys
    A->>J: Create job
    A->>P: Start background task
    A-->>B: 202 job_id
    B->>A: GET /api/jobs/{job_id}/events
    A->>J: Subscribe (replays stored events)
    P->>J: step reading_source
    J-->>B: event: step
    P->>J: step consulting_archives, and so on
    J-->>B: event: step
    P->>J: done (card) or error (message)
    J-->>B: event: done or error
    A-->>B: Stream closes
```

Submitting a source returns immediately with a job id. The job runs in the background and publishes `step` events, then one terminal `done` or `error` event. The job manager keeps the events of each job in memory for 15 minutes, so a browser that connects late first receives everything it missed.

## 3. Verify pipeline

```mermaid
flowchart TD
    S["Extracted source text"] --> X["LLM: extract up to 5 checkable claims"]
    X --> Q{"Any claims?"}
    Q -- no --> ERR["Job error: no checkable claims"]
    Q -- yes --> T["Search by depth for each claim, in parallel"]
    T --> C["Merge results, drop repeated URLs, number citations from 1"]
    C --> L["LLM: judge each claim using only the numbered evidence"]
    L --> Z{"Any citations found?"}
    Z -- no --> U["Mark every claim UNVERIFIED"]
    Z -- yes --> G
    U --> G["Verdict guard"]
    G --> R1["Drop citation ids that do not exist"]
    R1 --> R2["Claim with no citation becomes UNVERIFIED"]
    R2 --> R3["All claims UNVERIFIED means overall UNVERIFIED"]
    R3 --> R4["Make overall verdict consistent with the claims"]
    R4 --> D["Card draft with report and citations"]
```

The verdict guard (`backend/src/resources/pipelines/verdict_guard.py`) is plain code that runs after the model. Its rules:

1. Citation ids that are not in the citation list are removed from each claim.
2. A claim left without a citation becomes `UNVERIFIED`.
3. If every claim is `UNVERIFIED`, or there are no claims, the overall verdict is `UNVERIFIED`.
4. With a single claim, the overall verdict equals that claim's verdict.
5. `VERIFIED` overall requires every claim to be `VERIFIED`. Otherwise it becomes `MOSTLY_ACCURATE`. `UNVERIFIED` claims are ignored in this check when other claims have verdicts.
6. If no claim is `VERIFIED` or `MOSTLY_ACCURATE`, the overall verdict cannot be either of them. It becomes the most common of `MISLEADING` and `DISPUTED`, and a tie goes to `MISLEADING`.

The Explain pipeline is shorter: the model finds the topic and up to 3 search queries, the selected provider searches them, and the model writes the four explanation sections with `[n]` markers. Markers that do not match a real citation are removed.

### Library sources

After the topic (Explain) or the claims (Verify) are extracted, both pipelines look for earlier library cards about the same subject (ackend/src/resources/pipelines/library_context.py, using ind_related_for_text in the card repository). Matching is strict. Terms are lowercase words of 4 or more letters or digits, minus common filler words. A card qualifies only if it shares at least 2 distinct terms with the text and at least one of them is in its title or tags. Title and tag terms score 3 and summary terms score 1, so hydrochloric acid does not match a card about hydrofluoric acid on the word acid alone.

During fresh Standard research, the matched cards contribute cited web sources, at most 4 sources from 2 cards. They are added after the Tavily results, marked From your library (KAT-0NN):, and de-duplicated by URL. The web search always runs, a card's generated text and verdicts are never passed to the model, and the prompts tell the model to cite a library source only when it directly supports a statement. If the lookup fails, it is logged and skipped.

### Shared results and topic checks

The library matches transient input against existing public output fields. In Standard, a strong same-mode title or single-claim match can reuse a book without a provider request. Ambiguous candidates can receive a model comparison; requests for fresh evidence and materially different claims proceed to research. A hit returns the existing ID through the usual SSE completion event. When a fresh run uses citations from a related book, it still evaluates the cited evidence.

Scholarly bypasses completed-book reuse. OpenAlex returns bounded abstract excerpts with optional work metadata. The backend deduplicates citations across queries and tracks which citations each claim retrieved. Verify limits each verdict to those citation IDs and marks unsupported claims unverified. Explain needs at least one valid citation marker. The reader chooses whether to retry or use Standard when scholarly evidence is insufficient.

A follow-up uses its parent book's published content as the topic anchor. The optional selected answer must be linked to that parent. The API can return `clarify` or `new_book` before starting research. Each finished answer is also a standalone catalogue entry. For an expanded reader or PDF, the client maps local citation IDs into one numbered source list and deduplicates matching URLs.

Only the backend connects to the private database schema, using a bounded connection pool. The web client and Manifest V3 side panel share intake, SSE and book rendering. PostgreSQL persists books and links across backend restarts. Jobs, retry keys and rate-limit counters live in process memory. Narration audio is a regenerable local cache. Local development without a database URL can use SQLite.

## 4. Card data model

```mermaid
classDiagram
    class LibraryCard {
        +string id
        +string call_number
        +string created_at
        +string mode
        +string source_type
        +string source_label
        +string title
        +string[] tags
        +string summary
        +string audio_url
    }
    class ExplanationSections {
        +string mental_model
        +string deep_dive
        +string nuances_and_misconceptions
        +string curiosity_prompt
    }
    class VerificationReport {
        +string overall_verdict
        +string confidence_note
        +string missing_context
    }
    class FactClaimResult {
        +string claim
        +string verdict
        +string explanation
        +int[] citation_ids
    }
    class SourceCitation {
        +int id
        +string title
        +string url
        +string domain
        +string snippet
    }
    LibraryCard "1" o-- "0..1" ExplanationSections : explain mode
    LibraryCard "1" o-- "0..1" VerificationReport : verify mode
    LibraryCard "1" o-- "*" SourceCitation : citations
    VerificationReport "1" o-- "*" FactClaimResult : claims
    FactClaimResult ..> SourceCitation : cites by id
```

`mode` is `explain` or `verify`. `research_depth` is `standard` (the default) or `scholarly`. `source_type` is one of `text`, `url`, `pdf`, `docx`, `youtube`, `voice` or `image`. Verdicts are `VERIFIED`, `MOSTLY_ACCURATE`, `DISPUTED`, `MISLEADING` or `UNVERIFIED`. An Explain card has `explanation_sections` and no report. A Verify card has a `verification_report` and no sections. In Postgres, `katalog.cards` has UUID identity, a unique catalogue sequence, searchable output fields, tags, and JSONB report/section and citation payloads. `katalog.card_followups` stores root/result pairs and link times. The unique pair constraint avoids duplicate links. A new public answer and its link commit in one transaction. Schema migrations live in the root [migrations directory](../migrations/).

## 5. Backend module layout

```mermaid
flowchart TD
    M["main.py: app, CORS, static files, routers"] --> R["api_endpoints/routers"]
    R --> RS["system: health"]
    R --> RP["process: submit and event stream"]
    R --> RL["library: list and detail"]
    R --> RA["audio: transcribe and narrate"]
    RP --> JM["resources/jobs: job manager"]
    RP --> PR["resources/pipelines: runner, explain, verify, prompts, verdict guard"]
    PR --> EX["resources/extractors: text, url, youtube, pdf, docx, image"]
    PR --> CL["resources/clients: nebius, tavily, openalex, elevenlabs"]
    PR --> DBR["resources/db: card repository"]
    RL --> DBR
    RA --> CL
    RA --> DBR
    M --> CS["core_specs: config file and loaders"]
    M --> SD["resources/seed: sample cards"]
    SD --> DBR
    R --> UT["utils: logger, rate limiter"]
```

Each router reads its path, tag and rate limit from `core_specs/configuration/config_file.json`. Pipelines receive plain extracted text, so they do not depend on where the source came from.

## Design decisions

- **Event stream instead of polling.** A job takes 10 to 30 seconds. Server-sent events let the UI show each step as it happens, with no repeated requests. Events are stored per job, so a client that connects after the job started or finished still receives the whole history.
- **Tavily Extract for URLs.** The server never downloads a URL a user typed. Tavily fetches and cleans the page, which removes a whole class of server-side request forgery risks. Links with credentials, IP addresses and `localhost` are also rejected before the call.
- **Verdict guard.** A language model can claim a source supports a verdict when it does not. The guard enforces the citation rule in code, so an unsupported verdict can never be stored as anything but `UNVERIFIED`.
- **Untrusted content in prompts.** Source text, search evidence and extracted claims are wrapped in delimiter tags, angle brackets inside them are escaped, and the system prompt tells the model to treat everything inside the tags as data, not instructions.
- **Structured model output.** The model client asks for JSON that matches a schema, tolerates fenced or long answers, retries once on malformed output and doubles the token limit once when an answer is cut off.
- **Optional Redis.** Redis is off by default (`REDIS_ENABLED=false`). When it is off, the cache helpers return empty results, so the primary library uses the configured database directly.
- **Cached narration.** Audio is written to `backend/static/audio/<card_id>.mp3` the first time it is requested and reused afterwards, which saves speech credits.
- **Bounded input and jobs.** Source text is cut at 12,000 characters, uploads and recordings are limited to 10 MB, and research, library and audio routes have per-minute rate limits.

### Image input

`POST /api/process-file` also accepts PNG, JPEG, WEBP and GIF images. The router checks the file's magic bytes and rejects SVG with `415`. It returns `400` when `NEBIUS_VLM_MODEL` is unset, before any job exists. `image_extractor` sends the image to the Nebius vision model (`nebius_client.describe_image`, the same OpenAI-compatible client) as a base64 data URL in a multimodal message. The system prompt asks for a faithful description plus a verbatim transcription of visible text, and treats text in the image as untrusted content. The answer becomes the `ExtractedSource` text with a transient extraction label. The public card uses the label `Image`, and the Explain or Verify pipeline continues as for any other source. The optional note is also passed to the vision model, delimited as untrusted text.

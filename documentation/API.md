# API reference

Base URL during development: `http://localhost:8000`. Interactive docs are served at `/docs`. All JSON field names are snake_case.

## Conventions

- Errors are JSON: `{ "detail": "<message>" }`.
- Limited routes use short-lived keyed counters derived from the client address. When it is exceeded the response is `429 {"detail": "Request rate limit exceeded. Please try again later."}`.
- Request bodies that do not match the expected shape (for example a missing file field, or a wrong query value) return `422`.

| Method | Path | Purpose | Rate limit |
| --- | --- | --- | --- |
| GET | `/` | Liveness check | 25/min |
| GET | `/health` | Lightweight website wake-up; returns `{"status":"ok"}` without a library query | none |
| GET | `/api/health` | Status, library size, configured services | 60/min |
| POST | `/api/process` | Start a job from text, a link or a transcript | 10/min |
| POST | `/api/process-file` | Start a job from a PDF, DOCX or image upload | 10/min |
| GET | `/api/jobs/{job_id}/events` | Follow a job as an event stream | 30/min |
| GET | `/api/library` | List and search cards | 60/min |
| GET | `/api/library/{card_id}` | One card and related card ids | 60/min |
| GET | `/api/library/{parent_id}/followups` | Page through a book's published answers | 60/min |
| POST | `/api/library/{parent_id}/followups` | Check topic and submit an independent question | 10/min |
| POST | `/api/library/{card_id}/narrate` | Create or fetch the card's narration | 10/min |
| POST | `/api/transcribe` | Turn a recording into text | 10/min |
| GET | `/static/audio/{card_id}.mp3` | Cached narration audio | none |

## GET /

Confirms the backend is running.

Response `200`:

```json
{ "status": "ok", "message": "Backend running successfully, ready to use other endpoints", "redis": "disabled" }
```

`redis` is `disabled`, `connected` or `unavailable`.

```bash
curl http://localhost:8000/
```

## GET /api/health

Response `200`:

```json
{
  "status": "ok",
  "library_count": 4,
  "services": { "nebius": true, "tavily": true, "elevenlabs": false }
}
```

A service flag is `true` when its API key is set. Keys are never returned.

```bash
curl http://localhost:8000/api/health
```

## Submission, reuse and privacy

The three submission routes accept an optional `Idempotency-Key` header. Generate a random UUID v4 for each submission and reuse it only when retrying that submission. The API retains recent retry keys in process memory. In Standard, a clear equivalent book in the requested mode can complete through the same job/event flow with `reused: true`. A request for current evidence or a materially different claim can trigger fresh research.

All three submission routes accept optional `research_depth` as `standard` (default) or `scholarly`. Standard uses Tavily. Scholarly uses OpenAlex abstracts and bypasses completed-book reuse. Retry and in-flight matching distinguish the two depths. A missing OpenAlex key returns HTTP 503 for a Scholarly submission. A provider failure after acceptance produces an SSE error.

Published cards include `research_depth`. Citations may include `doi`, `publication_year`, `publication_type`, `venue` and `evidence_level` (either `abstract` or `web_excerpt`). Older citations can omit these fields.

Inputs are transient. Explain and Verify publish outputs in the shared library. Source labels are generic; published citations must have suitable public URLs. Requests or outputs containing recognized personal or sensitive details can be refused. Do not send personal information.

## POST /api/process

Starts a background job and returns its id.

Request (JSON):

| Field | Type | Notes |
| --- | --- | --- |
| `mode` | string | `explain` or `verify` |
| `research_depth` | string, optional | `standard` (default) or `scholarly` |
| `source_type` | string | `text`, `url`, `youtube` or `voice` |
| `content` | string | The text, the link, or the transcript. Must not be empty. Text is cut at 12,000 characters. |
| `note` | string, optional | A question or context about the source, typed or dictated. Trimmed; empty or whitespace-only counts as absent. At most 1,000 characters. |

Response `202`:

```json
{ "job_id": "3f2b8c1d0a7e4b5c9d6e1f2a3b4c5d6e" }
```

Status codes:

| Code | Meaning |
| --- | --- |
| 202 | Job created |
| 400 | Invalid `mode`, invalid `source_type`, empty `content`, or a `note` longer than 1,000 characters |
| 422 | The body is not valid JSON of the expected shape |
| 429 | Rate limit |
| 503 | A required provider key for the chosen depth or source type is missing |

The note is passed to the model as clearly delimited, untrusted text. Explain uses it to focus the explanation on the question or context. Verify uses it as context or a specific question to address. It never changes the instructions. Without a note, requests behave as before.

All input checks run before the job is created. Problems with the source itself (an unreadable link, a video without captions) are reported later as an `error` event.

Two fallbacks keep some unreadable sources usable. A site-limited excerpt can supply article context, and video title/channel metadata can supply context when captions are unavailable. Publication replaces input-specific labels with generic ones. If neither works, the job ends with an `error` event, for example "This site does not allow automatic reading. Paste the text of the page instead."

```bash
curl -X POST http://localhost:8000/api/process \
  -H "Content-Type: application/json" \
  -d '{"mode": "verify", "source_type": "text", "content": "The Great Wall of China is visible from space."}'
```

## POST /api/process-file

Starts a job from an uploaded document or image.

Request (multipart form):

| Field | Type | Notes |
| --- | --- | --- |
| `file` | file | `.pdf`, `.docx`, `.png`, `.jpg`, `.jpeg`, `.webp` or `.gif`, at most 10 MB |
| `mode` | string | `explain` or `verify` |
| `research_depth` | string, optional | `standard` (default) or `scholarly` |
| `note` | string, optional | Same as `note` in `POST /api/process`: trimmed, at most 1,000 characters |

Response `202`: `{ "job_id": "..." }`

| Code | Meaning |
| --- | --- |
| 202 | Job created |
| 400 | Invalid `mode`, the file is empty, the `note` is longer than 1,000 characters, or an image was sent while `NEBIUS_VLM_MODEL` is not set |
| 413 | The file is larger than 10 MB |
| 415 | Only PDF, DOCX and image files are supported (`.doc` is rejected). SVG images are rejected with "SVG images are not supported; upload PNG, JPG, WEBP or GIF". An image whose bytes are not PNG, JPEG, WEBP or GIF is rejected too |
| 422 | The `file` field is missing |
| 429 | Rate limit |
| 503 | A required provider key for the chosen depth or source type is missing |

```bash
curl -X POST http://localhost:8000/api/process-file \
  -F "mode=explain" \
  -F "file=@paper.pdf"
```

### Image input

Images are checked by their leading bytes (PNG, JPEG, WEBP or GIF), and the extension must agree that the file is an image. The image is sent to the vision model named by `NEBIUS_VLM_MODEL` as a base64 data URL. The model's description and transcription of any visible text becomes the source text, and the published source label is `Image`. The card's `source_type` is `image`. If `note` is given, it is also shown to the vision model as untrusted text so the description can focus on it. Without `NEBIUS_VLM_MODEL` the request fails with `400` before a job is created.

## GET /api/jobs/{job_id}/events

Streams the job's progress as server-sent events (`text/event-stream`).

| Code | Meaning |
| --- | --- |
| 200 | Event stream |
| 404 | Unknown or expired job (jobs expire 15 minutes after creation) |
| 429 | Rate limit |

```bash
curl -N http://localhost:8000/api/jobs/3f2b8c1d0a7e4b5c9d6e1f2a3b4c5d6e/events
```

### Event format

Each event is an `event:` line, a `data:` line holding one JSON object, and a blank line. There are three event names:

| Event | Data | Notes |
| --- | --- | --- |
| `step` | `{ "index", "total", "key", "label" }` | Progress. `index` starts at 1. |
| `done` | `{ "card": <card>, "reused": true or false }` | The public result. Last event. |
| `error` | `{ "message": "<readable text>" }` | The job failed and no card was stored. Last event. |

Explain jobs have 4 steps: `reading_source`, `consulting_archives`, `drafting_specimen`, `binding_card`. Verify jobs have 5: `reading_source`, `extracting_claims`, `consulting_archives`, `weighing_evidence`, `binding_card`.

The stream closes after `done` or `error`. A client that connects late receives the events it missed first. The server sends `Cache-Control: no-cache` and `X-Accel-Buffering: no` so proxies do not buffer the stream.

### Sample transcript (Explain job)

```
event: step
data: {"index": 1, "total": 4, "key": "reading_source", "label": "Reading source"}

event: step
data: {"index": 2, "total": 4, "key": "consulting_archives", "label": "Consulting the archives"}

event: step
data: {"index": 3, "total": 4, "key": "drafting_specimen", "label": "Drafting the specimen"}

event: step
data: {"index": 4, "total": 4, "key": "binding_card", "label": "Binding the card"}

event: done
data: {"reused":false,"card": {"id": "9c1e...", "call_number": "KAT-005", "mode": "explain", "title": "...", "...": "..."}}
```

A failed job ends with:

```
event: error
data: {"message": "No transcript is available for this video."}
```

## GET /api/library

Returns a page of published cards, newest first.

Query parameters (all optional):

| Parameter | Values |
| --- | --- |
| `mode` | `explain` or `verify` |
| `source_type` | `text`, `url`, `pdf`, `docx`, `youtube`, `voice` or `image` |
| `limit` | 1–100, default 50 |
| `offset` | Nonnegative offset, default 0 |
| `q` | Up to 200 characters, matched against title, summary and tags |

| Code | Meaning |
| --- | --- |
| 200 | Array of cards (empty when nothing matches) |
| 422 | A parameter has an invalid value or `q` is too long |
| 429 | Rate limit |

```bash
curl "http://localhost:8000/api/library?mode=verify&q=space"
```

## GET /api/library/{card_id}

Response `200`:

```json
{ "card": { "id": "...", "...": "..." }, "related_ids": ["...", "..."] }
```

`related_ids` lists up to 5 other cards that share at least one tag.

| Code | Meaning |
| --- | --- |
| 200 | Card found |
| 404 | `Card not found` |
| 429 | Rate limit |

```bash
curl http://localhost:8000/api/library/9c1e0000000000000000000000000000
```

## GET and POST /api/library/{parent_id}/followups

GET returns a JSON array of linked public cards. Its `limit` defaults to 20 (range 1–100) and `offset` defaults to zero. An unknown parent returns 404.

POST accepts a 1–2,000-character `question`, a `mode` of `explain` or `verify`, an optional `research_depth`, and an optional `context_card_id` identifying an answer already linked to the parent. The parent always anchors the topic. In Standard, a previously linked, equivalent answer can complete immediately. Example payload:

```json
{"question":"How does shading affect this process?","mode":"explain"}
```

| HTTP status | Response | Client action |
| --- | --- | --- |
| 202 | `{"job_id":"…"}` | Subscribe to the job stream. A successful result is readable independently and linked under the parent. |
| 200 | `{"decision":"new_book"}` | Offer a fresh intake with the draft or let the reader revise it. |
| 200 | `{"decision":"clarify"}` | Ask the reader to explain how the question relates to this book. |

Both 200 decisions leave the library untouched. A missing parent returns 404, and a context ID unrelated to the parent returns 400. Input checks, service availability and rate limiting also apply.

## POST /api/library/{card_id}/narrate

Creates a spoken version of the card, or returns the existing one. The script contains the title, the summary and, for Verify cards, the overall verdict and each claim with its verdict, at most 1,200 characters. The audio is saved as `static/audio/<card_id>.mp3` and the card's `audio_url` is updated. Resolve this endpoint before playback so an expired local cache can be regenerated after a backend restart.

Response `200`:

```json
{ "audio_url": "/static/audio/9c1e0000000000000000000000000000.mp3" }
```

| Code | Meaning |
| --- | --- |
| 200 | Audio ready |
| 404 | `Card not found` |
| 429 | Rate limit |
| 502 | The speech service failed (for example, the configured voice is not available on your plan) |
| 503 | `ELEVENLABS_API_KEY` is not configured |

```bash
curl -X POST http://localhost:8000/api/library/9c1e0000000000000000000000000000/narrate
curl -o card.mp3 http://localhost:8000/static/audio/9c1e0000000000000000000000000000.mp3
```

## POST /api/transcribe

Transcribes a recording.

Request (multipart form): field `audio`, at most 10 MB, one of `.webm`, `.mp3`, `.wav`, `.ogg`, `.mp4`, `.m4a`.

Response `200`:

```json
{ "transcript": "Why is the sky blue?" }
```

| Code | Meaning |
| --- | --- |
| 200 | Transcript returned |
| 400 | The audio file is empty |
| 413 | The audio is larger than 10 MB |
| 415 | Unsupported audio type |
| 422 | The `audio` field is missing |
| 429 | Rate limit |
| 502 | The speech service failed |
| 503 | `ELEVENLABS_API_KEY` is not configured |

```bash
curl -X POST http://localhost:8000/api/transcribe -F "audio=@question.webm"
```

## Card object

```json
{
  "id": "9c1e0000000000000000000000000000",
  "call_number": "KAT-005",
  "created_at": "2026-01-01T12:00:00+00:00",
  "mode": "verify",
  "source_type": "text",
  "source_label": "Pasted text",
  "title": "Is the Great Wall visible from space?",
  "tags": ["geography", "myths"],
  "summary": "...",
  "explanation_sections": null,
  "verification_report": {
    "overall_verdict": "MISLEADING",
    "confidence_note": "...",
    "claims": [
      {
        "claim": "The Great Wall of China is visible from space.",
        "verdict": "MISLEADING",
        "explanation": "...",
        "citation_ids": [1, 2]
      }
    ],
    "missing_context": "..."
  },
  "citations": [
    { "id": 1, "title": "...", "url": "https://...", "domain": "example.org", "snippet": "..." }
  ],
  "audio_url": null
}
```

Explain cards have `explanation_sections` (`mental_model`, `deep_dive`, `nuances_and_misconceptions`, `curiosity_prompt`) and a null `verification_report`. Verdicts are `VERIFIED`, `MOSTLY_ACCURATE`, `DISPUTED`, `MISLEADING` or `UNVERIFIED`. `call_number` is `KAT-` followed by the card's sequence number, at least 3 digits.

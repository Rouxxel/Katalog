# API reference

Base URL during development: `http://localhost:8000`. Interactive docs are served at `/docs`. All JSON field names are snake_case.

## Conventions

- Errors are JSON: `{ "detail": "<message>" }`.
- Every endpoint has a per-minute rate limit per client address. When it is exceeded the response is `429 {"detail": "Request rate limit exceeded. Please try again later."}`.
- Request bodies that do not match the expected shape (for example a missing file field, or a wrong query value) return `422`.

| Method | Path | Purpose | Rate limit |
| --- | --- | --- | --- |
| GET | `/` | Liveness check | 25/min |
| GET | `/api/health` | Status, library size, configured services | 60/min |
| POST | `/api/process` | Start a job from text, a link or a transcript | 10/min |
| POST | `/api/process-file` | Start a job from a PDF, DOCX or image upload | 10/min |
| GET | `/api/jobs/{job_id}/events` | Follow a job as an event stream | 30/min |
| GET | `/api/library` | List and search cards | 60/min |
| GET | `/api/library/{card_id}` | One card and related card ids | 60/min |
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

## POST /api/process

Starts a background job and returns its id.

Request (JSON):

| Field | Type | Notes |
| --- | --- | --- |
| `mode` | string | `explain` or `verify` |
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
| 503 | `NEBIUS_API_KEY` or `TAVILY_API_KEY` is not configured |

The note is passed to the model as clearly delimited, untrusted text. Explain uses it to focus the explanation on the question or context. Verify uses it as context or a specific question to address. It never changes the instructions. Without a note, requests behave as before.

All input checks run before the job is created. Problems with the source itself (an unreadable link, a video without captions) are reported later as an `error` event.

Two fallbacks keep some unreadable sources usable, and both show on the card in `source_label`. When a page cannot be fetched, the excerpt of a search limited to the same site is used and the label ends in `(excerpt)`. When a video has no transcript, its title and channel are used and the label ends in `(no transcript)`. If neither works, the job ends with an `error` event, for example "This site does not allow automatic reading. Paste the text of the page instead."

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
| 503 | `NEBIUS_API_KEY` or `TAVILY_API_KEY` is not configured |

```bash
curl -X POST http://localhost:8000/api/process-file \
  -F "mode=explain" \
  -F "file=@paper.pdf"
```

### Image input

Images are checked by their leading bytes (PNG, JPEG, WEBP or GIF), and the extension must agree that the file is an image. The image is sent to the vision model named by `NEBIUS_VLM_MODEL` as a base64 data URL. The model's description and transcription of any visible text becomes the source text, and the file name is the source label. The card's `source_type` is `image`. If `note` is given, it is also shown to the vision model as untrusted text so the description can focus on it. Without `NEBIUS_VLM_MODEL` the request fails with `400` before a job is created.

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
| `done` | `{ "card": <card> }` | The stored card. Last event. |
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
data: {"card": {"id": "9c1e...", "call_number": "KAT-005", "mode": "explain", "title": "...", "...": "..."}}
```

A failed job ends with:

```
event: error
data: {"message": "No transcript is available for this video."}
```

## GET /api/library

Returns an array of cards, newest first.

Query parameters (all optional):

| Parameter | Values |
| --- | --- |
| `mode` | `explain` or `verify` |
| `source_type` | `text`, `url`, `pdf`, `docx`, `youtube`, `voice` or `image` |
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

## POST /api/library/{card_id}/narrate

Creates a spoken version of the card, or returns the existing one. The script contains the title, the summary and, for Verify cards, the overall verdict and each claim with its verdict, at most 1,200 characters. The audio is saved as `static/audio/<card_id>.mp3` and the card's `audio_url` is updated.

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

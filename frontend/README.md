# Katalog frontend

Single-page app for the intake desk, the progress view, the card library and the specimen sheet. React 18 + Vite 7 + TypeScript (strict) + Tailwind CSS 4. Node 22 is required.

## Scripts

Run from this folder.

| Command | Purpose |
| --- | --- |
| `npm ci` | Install exact dependencies |
| `npm run dev` | Dev server on http://localhost:5173 (proxies `/api`, `/static` and `/health` to http://localhost:8000) |
| `npm run build` | Typecheck (`tsc -b`) and production build into `dist/` |
| `npm run preview` | Serve the production build locally |
| `npm run lint` | ESLint |
| `npm test` | Unit tests (`vitest run`) |

On Windows, if `npm run dev` exits when started from a tool shell, start it with `node node_modules/vite/bin/vite.js`.

## Structure

```
src/
  main.tsx, App.tsx          # Entry point and page layout
  api/
    client.ts                # fetch wrappers for every backend endpoint, ApiError
    sse.ts                   # Parses and reduces job events
    types.ts                 # Types that mirror the API
  components/
    intake/                  # IntakeDesk, ModeToggle, FileDrop, MicButton
    progress/                # IndexingProgress (step list for a running job)
    library/                 # CardGrid, FilterBar
    cards/                   # SpecimenCard, SpecimenSheet, VerdictStamp, CitationPill, AudioPill
    layout/                  # Header, PaperGrain
  hooks/                     # useJob, useLibrary, useNarration, useRecorder
  lib/                       # Pure helpers (steps, verdicts, related cards, card text, intake rules)
  index.css, App.css         # Design tokens and global styles
```

## Configuration

Settings are read from Vite environment variables. Copy `.env.example` to `.env.local` to change them. Variables are baked in at build time, so rebuild after changing them.

| Variable | Purpose |
| --- | --- |
| `VITE_API_BASE_URL` | Address of the backend, for example `https://api.katalog.app`. When set, every API call, the job event stream and every narration audio URL is prefixed with it. When empty, the app calls the same origin, which works with the dev proxy below. The backend must allow the frontend origin through its CORS settings. |
| `VITE_USE_MOCK_API` | Set to `true` to run without a backend. The app serves four sample cards, accepts submissions and simulates the progress steps over about six seconds before adding a generated card. Library filtering and search work on the sample list. Narration and voice transcription report "Not available in mock mode". No network calls are made. |

For a static demo build, run `VITE_USE_MOCK_API=true npm run build` (on PowerShell, set `$env:VITE_USE_MOCK_API="true"` first).

**Website wake-up.** Set `VITE_BACKEND_KEEPALIVE=true` in the Vercel build environment to call `/health` on page load and every 180 seconds while open. Default off. Mock builds skip these calls.

## Public reader and Chrome

The website lists books in pages of 50. Open a book to get a reloadable URL containing its public ID. Its **Follow up** section loads 20 answers at a time and accepts independent contributions. A question can refer to a selected answer while the original book anchors the topic. If Katalog suggests a new book, the draft stays in memory until you choose to submit it. The reader preserves the publication date of reused books and combines citations at the end of an expanded book and its PDF.

Run `npm run build:sidepanel` from this directory and load `sidepanel_template/dist/` in Chrome. The narrow panel shares intake, result and follow-up components and displays one page at a time. [Extension configuration and smoke check](../sidepanel_template/README.md).

Choose **Standard** for the usual search or **Scholarly** to look for academic works. Both work with Explain and Verify on the intake desk and on follow-ups. The reader and downloaded PDF label abstract-only evidence and display available publication details in Sources.

## API proxy

The app calls relative URLs such as `/api/library`. In development `vite.config.ts` forwards `/api`, `/static` (narration audio) and `/health` to the backend on http://localhost:8000, so the browser sees one origin and no CORS setup is needed. To use a different backend address, change the `backend` constant in `vite.config.ts`. The proxy only applies to the dev server. A Vercel build uses `VITE_API_BASE_URL` to call the Render origin directly. A same-origin production setup must forward these paths to the API.

Job progress arrives through `GET /api/jobs/{job_id}/events`, read with the browser `EventSource` API and parsed in `src/api/sse.ts`.

## Design tokens

Colors, typography, spacing and motion live in `src/index.css`. They follow [../documentation/AESTHETIC.md](../documentation/AESTHETIC.md).

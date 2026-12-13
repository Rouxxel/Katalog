# Product Requirements Document (PRD): **Katalog**

## 1. Product Overview
* **Product Name:** Katalog
* **Tagline:** *A shared, source-backed library for deep understanding and verified truth.*
* **Core Concept:** A web application inspired by the **Utopia Scholastic** aesthetic and historic European libraries that transforms passive information consumption into an active, shared public archive. Users input concepts, claims, news articles, PDFs, YouTube videos, or spoken voice queries, and Katalog either **explains concepts with live web-grounded citations** or **fact-checks claims**—storing every result as an interactive, audio-narrated **Archival Specimen Card**.
* **Hackathon Alignment:**
  * **Design Excellence (35%):** Tactile paper grain textures, warm European library wood/leather browns accented with encyclopedic Royal Blue (`#4575f3`) and digital Aqua/Teal (`#5bd0bb`), editorial serif + archival monospace typography, and physical card transitions.
  * **Creativity & Originality (30%):** Rejects generic dark-mode SaaS AI wrappers in favor of an optimistic, scholarly archival desk where digital verification feels tangible.
  * **Purpose & Impact (20%):** Solves information hoarding, shallow AI hallucinations, and viral misinformation across text, articles, PDFs, video, and voice.
  * **Execution (15%):** FastAPI + Nebius Token Factory + Tavily + ElevenLabs pipeline with pre-seeded archival cards for an airtight 2–3 minute live demo.
  * **ElevenLabs Bonus Prize:** Dual integration of ElevenLabs Speech-to-Text (voice inquiry/claim capture) and Text-to-Speech ("Archivist Audio Briefing").

---

## 2. Target Audience & User Pain Points
1. **The Curious Learner / Researcher:** Wants clear, intuitive explanations of complex topics without AI hallucinations or missing real-world citations.
2. **The Critical Reader / Media Consumer:** Encounters viral claims, dense PDFs, news articles, or YouTube videos and wants rapid, transparent claim-by-claim fact-checking with primary sources.
3. **The Digital Hoarder:** Saves links and notes across devices but never revisits them because flat bookmark lists lack structure, synthesis, and emotional warmth.

---

## 3. Aesthetic, Visual Direction & Design System

### 3.1 Visual Philosophy: *Utopia Scholastic × European Old Library*
* **Surface & Tactility:** The viewport should feel like heavy, warm cotton-rag archival paper resting on dark walnut library tables—never flat `#FFFFFF` or sterile `#000000`.
* **Paper Texture Overlay:** Full-viewport subtle SVG `feTurbulence` paper grain overlay (`pointer-events: none`, low opacity `0.035–0.05`, `mix-blend-mode: multiply`) plus soft vignette edge shading and crisp `1px` double-ruled editorial borders.
* **Motion & Micro-Interactions:** Smooth, weighted physical transitions (cubic-bezier easing mimicking sliding index cards, rubber-stamp ink impressions on newly verified cards, subtle page-lift hover shadows, and an analog waveform indicator during ElevenLabs playback).

### 3.2 Color Palette
| Token | Hex | Role & Usage |
| :--- | :--- | :--- |
| `--bg-paper` | `#F4EDE1` | Primary parchment card & workspace surface |
| `--bg-paper-deep` | `#E8DEC8` | Secondary recessed drawers, intake tray, callout boxes |
| `--bg-walnut` | `#2B1E16` | Dark European library wood header, sidebar, or frame accents |
| `--brown-mahogany` | `#4A3326` | Primary editorial headings, borders, heavy ink |
| `--brown-umber` | `#6E503D` | Secondary body copy, metadata labels, divider rules |
| `--brown-sepia` | `#9C7E66` | Muted timestamps, catalog codes, inactive borders |
| `--accent-royal` | `#4575F3` | **Royal Blue** — Classic encyclopedia links, "Explain Mode" badges, primary CTAs, citation pills |
| `--accent-aqua` | `#5BD0BB` | **Aqua / Teal** — Digital verification highlights, "Verified" stamps, ElevenLabs audio waveform & live status |
| `--status-disputed` | `#C86D2D` | Warm amber/ochre for "Nuanced / Disputed" claims |
| `--status-false` | `#A63A3A` | Deep archival crimson for "Misleading / False" claims |

### 3.3 Typography
* **Display & Card Titles:** Editorial high-contrast serif (`Instrument Serif`, `Playfair Display`, or `Cormorant Garamond`).
* **Body & Explanations:** Clean humanist serif or readable editorial sans (`Newsreader`, `Source Serif 4`, or `Plus Jakarta Sans`).
* **Catalog Numbers, Citations & Timestamps:** Monospace (`JetBrains Mono` or `IBM Plex Mono`) formatted like library call numbers (e.g., `KAT-2026-042 // VERIFIED`).

---

## 4. Functional Requirements & Core User Flows

### 4.1 Universal Intake Desk (Multimodal Input)
Users select between two primary modes—**Explain** (Royal Blue `#4575f3`) and **Verify** (Aqua/Teal `#5bd0bb`)—and submit content via any of four input channels:
1. **Text / Claim / Concept Prompt:** Freeform question, topic, or pasted statement.
2. **Web / News Article URL:** Automatic scraping and clean main-body extraction.
3. **PDF Document Upload:** Drag-and-drop PDF parsing (extracting text and page references).
4. **YouTube Video URL:** Automatic transcript/caption extraction (with video title and metadata) to explain key concepts or fact-check video claims.
5. **Voice Input (ElevenLabs STT):** Hold-to-speak or click-to-record microphone button in the Intake Desk; audio is transcribed via ElevenLabs STT and populates the prompt/claim automatically.

### 4.2 Mode A: **Explain** (Fact-Grounded Concept Synthesis)
* **Input:** Concept question, article, PDF, YouTube link, or voice query.
* **Processing:**
  1. Backend extracts core topic and sub-questions.
  2. Readers select Standard web research with Tavily or Scholarly research with OpenAlex abstracts. The default is Standard.
  3. **Nebius Token Factory** LLM synthesizes an editorial **Concept Specimen Sheet** containing:
     * **Title & Library Call Number**
     * **Executive Essence** (2–3 crisp sentences)
     * **Clear Breakdown & Mental Model / Analogy**
     * **Nuances & Common Misconceptions** ("What Most People Miss")
     * **Numbered Inline Citations** linked to the numbered sources
     * **Curiosity Thread / Next Question** to encourage deeper exploration

### 4.3 Mode B: **Verify** (Claim & Source Fact-Checking)
* **Input:** A specific claim, news article URL, PDF report, YouTube video link, or spoken claim.
* **Processing:**
  1. **Nebius Token Factory** LLM extracts 1 to 5 atomic, checkable factual claims from the input.
  2. The selected provider runs targeted searches for each extracted claim. Scholarly verifies against abstracts retrieved for that claim.
  3. **Nebius Token Factory** evaluates evidence and generates a structured **Verification Dossier**:
     * **Overall Credibility Stamp** (`VERIFIED`, `MOSTLY ACCURATE`, `DISPUTED / NUANCED`, `MISLEADING`, `UNVERIFIED`)
     * **Claim-by-Claim Breakdown:** Each claim paired with its verdict badge, concise evidence synthesis, and clickable source citations.
     * **Missing Context Note:** Highlights framing omissions or cherry-picked statistics.

### 4.4 Shared public library and follow-ups
* **Card Catalog Grid:** Anyone can read published Explain and Verify books in a shared Supabase Postgres library. New libraries start with four sample books. Earlier local outputs can be imported after explicit review.
* **Filter & Search:** Filter by Mode (`All`, `Explanations`, `Fact-Checks`), Source Type (`Web`, `PDF`, `YouTube`, `Voice/Text`), or search by keyword/tag.
* **Inspectable Specimen Drawer / Modal:** Clicking any card smoothly opens the full editorial Specimen Sheet with clickable citations, source preview, and margin notes.
* **Serendipity / Cross-Reference:** Displays related cards in the public library based on overlapping tags or concepts.

* **Reuse:** An equivalent existing output in the same mode retains its ID and publication date. Requests for fresh evidence or a materially different claim receive fresh research.
* **Follow up:** Anyone may contribute an independent question inside a book. Completed answers appear as linked, standalone books. The root's published topic anchors every question. A reader can revise a drifting question or carry it to a fresh intake. References remain last in the expanded reader and PDF.
* **Anonymous contribution:** Both clients display a warning before submission. Inputs, account identifiers and per-reader histories are outside the public data model. The server checks published output for sensitive content. No public edit or delete action is provided.
* **Chrome side panel:** Submit a source, watch progress, read the output and contribute follow-ups while browsing. Full catalogue browsing belongs to the website.

### 4.5 Archivist Audio Companion (ElevenLabs TTS)
* Every Specimen Card includes a **"Listen to Archivist"** button styled with Aqua/Teal (`#5bd0bb`) accents.
* Clicking generates or plays a warm, documentary-style spoken narration summarizing the explanation or fact-check verdict, accompanied by a smooth animated waveform.

---

## 5. Technical Architecture

### 5.1 Tech Stack
* **Frontend:** React 18 + Vite + TypeScript + Tailwind CSS (plus custom CSS for SVG paper grain filters, book-spine/card borders, and keyframe stamp/page transitions).
* **Backend:** Python 3.11+ with **FastAPI**, Pydantic v2, `httpx`, `pypdf` (PDF parsing), `youtube-transcript-api` (YouTube transcripts), and `trafilatura` / `BeautifulSoup4` (article extraction).
* **AI & Data APIs:**
  * **Nebius Token Factory** (OpenAI-compatible SDK pointing to `https://api.tokenfactory.nebius.com/v1/` with JSON schema structured outputs).
  * **OpenAlex Works API** for Scholarly research, with abstract-only evidence and publication metadata.
  * **Tavily Search API** (`tavily-python` / REST API for real-time web retrieval and source URLs/snippets).
  * **ElevenLabs API** (Speech-to-Text for voice input + Text-to-Speech for Archivist narration).
* **Storage:** Supabase Postgres for public outputs and book links; SQLite remains available for local development and legacy import. Cached narration files can be regenerated on demand.

### 5.2 API Contract (FastAPI Endpoints)
| Method | Endpoint | Purpose | Request / Response Summary |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Service & API key check | Returns `{ status: "ok", library_count: int }` |
| `POST` | `/api/transcribe` | ElevenLabs STT | Accepts `multipart/form-data` audio blob → returns `{ transcript: string }` |
| `POST` | `/api/process` | Unified Explain / Verify pipeline | Accepts `{ mode: "explain" \| "verify", source_type: "text" \| "url" \| "youtube", content: string }` → returns saved `LibraryCard` |
| `POST` | `/api/process-pdf` | PDF Explain / Verify pipeline | Accepts `multipart/form-data` (`file`, `mode`) → extracts PDF text → returns saved `LibraryCard` |
| `GET` | `/api/library` | Page through public cards | Query params `?mode=&source_type=&q=` → returns `LibraryCard[]` |
| `GET / POST` | `/api/library/{id}/followups` | List public answers or submit an independent question | See [API reference](API.md) for pagination, topic decisions and job events |
| `GET` | `/api/library/{id}` | Fetch single Specimen Card | Returns full `LibraryCard` + related card IDs |
| `POST` | `/api/library/{id}/narrate` | ElevenLabs TTS audio | Generates/caches MP3 for card summary → returns `{ audio_url: string }` |

### 5.3 Core Data Model (`LibraryCard`)
```typescript
export type CardMode = "explain" | "verify";
export type SourceType = "text" | "url" | "pdf" | "youtube" | "voice";
export type VerdictStatus =
  | "VERIFIED"
  | "MOSTLY_ACCURATE"
  | "DISPUTED"
  | "MISLEADING"
  | "UNVERIFIED";

export interface SourceCitation {
  id: number;
  title: string;
  url: string;
  domain: string;
  snippet: string;
}

export interface FactClaimResult {
  claim: string;
  verdict: VerdictStatus;
  explanation: string;
  citation_ids: number[];
}

export interface LibraryCard {
  id: string;
  call_number: string; // e.g., "KAT-014"
  created_at: string;
  mode: CardMode;
  source_type: SourceType;
  source_label: string; // Public source-type label, such as "Image" or "PDF document"
  title: string;
  tags: string[];
  summary: string;
  // Populated when mode === "explain"
  explanation_sections?: {
    mental_model: string;
    deep_dive: string;
    nuances_and_misconceptions: string;
    curiosity_prompt: string;
  };
  // Populated when mode === "verify"
  verification_report?: {
    overall_verdict: VerdictStatus;
    confidence_note: string;
    claims: FactClaimResult[];
    missing_context: string;
  };
  citations: SourceCitation[];
  audio_url?: string;
}
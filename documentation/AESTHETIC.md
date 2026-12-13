# AESTHETIC.md — **Katalog** Design System
**Theme:** *Utopia Scholastic × Historic European Library*  
**Design Goal:** Achieve unmistakable **Design Excellence (35%)** by making a modern multimodal AI verification & learning tool feel like a warm, physical, cotton-rag archival desk rather than a sterile dark-mode SaaS dashboard.

---

## 1. Core Aesthetic Philosophy

1. **Tactile Paper Over Flat Pixels:** Every surface mimics heavy uncoated archival stock (`300gsm` cotton paper), aged index cards, and bound encyclopedias resting on dark walnut reading tables.
2. **Optimistic Scholasticism:** Inspired by 19th-century European reading rooms (Trinity College Long Room, Bibliothèque Sainte-Geneviève) fused with optimistic mid-century encyclopedia design—intellectual, calm, curious, and trustworthy.
3. **Analogue Meets Digital Precision:** Warm heritage browns and aged parchment carry the editorial weight, while **Royal Blue (`#4575F3`)** and **Aqua / Teal (`#5BD0BB`)** act as crisp digital ink stamps, citation markers, and live acoustic waveforms.
4. **No Sterile Pure White or Pure Black:** Never use `#FFFFFF` or `#000000`. All contrast is built from deep roasted walnut/espresso inks against sunlit parchment.

---

## 2. Color System & Semantic Tokens

### 2.1 Primary Library Surfaces (The Paper & Wood)
| Token Name | Hex | RGB | Visual Role |
| :--- | :--- | :--- | :--- |
| `--bg-paper` | `#F4EDE1` | `244, 237, 225` | Primary viewport & Specimen Card parchment surface |
| `--bg-paper-raised` | `#FAF5EC` | `250, 245, 236` | Elevated active cards, open Specimen Sheet modal |
| `--bg-paper-deep` | `#E6DAC4` | `230, 218, 196` | Recessed card catalog drawers, intake tray, quote wells |
| `--bg-walnut` | `#2B1E16` | `43, 30, 22` | Top archival header bar, dark wood framing, active dark pills |
| `--bg-espresso` | `#1E140E` | `30, 20, 14` | Deepest shadow wells, audio player dock |

### 2.2 Library Ink & Hairline Borders (The Browns)
| Token Name | Hex | RGB | Visual Role |
| :--- | :--- | :--- | :--- |
| `--ink-mahogany` | `#3D281D` | `61, 40, 29` | Primary serif headlines, heavy editorial rules |
| `--ink-umber` | `#5E4333` | `94, 67, 51` | Primary body copy, explanation prose |
| `--ink-sepia` | `#8C6F5A` | `140, 111, 90` | Secondary metadata, timestamps, muted labels |
| `--border-brass` | `#B89B72` | `184, 155, 114` | Fine double-ruled borders, index tab dividers, brass accents |
| `--border-hairline` | `rgba(61, 40, 29, 0.16)` | — | Crisp `1px` card outlines and horizontal rules |

### 2.3 Signature Accents (Encyclopedic Blue & Digital Aqua)
| Token Name | Hex | RGB | Visual Role |
| :--- | :--- | :--- | :--- |
| `--accent-royal` | `#4575F3` | `69, 117, 243` | **Royal Blue** — "Explain Mode" active state, encyclopedia cross-links, numbered citation badges, primary submit CTA |
| `--accent-royal-soft` | `rgba(69, 117, 243, 0.12)` | — | Tinted Royal Blue highlight wash for Explain tabs & hover states |
| `--accent-aqua` | `#5BD0BB` | `91, 208, 187` | **Aqua / Teal** — "Verify Mode" active state, `VERIFIED` stamp seal, ElevenLabs TTS audio waveform, live STT pulse |
| `--accent-aqua-deep` | `#1F8A77` | `31, 138, 119` | High-contrast readable teal ink on light parchment paper |
| `--accent-aqua-soft` | `rgba(91, 208, 187, 0.16)` | — | Tinted Aqua wash for verified claim callouts & audio pills |

### 2.4 Archival Verdict Stamps
* **Verified (`VERIFIED`):** Border & ink `#1F8A77` with `#5BD0BB` glow/fill wash (`rgba(91, 208, 187, 0.18)`).
* **Mostly Accurate (`MOSTLY_ACCURATE`):** Royal Blue `#4575F3` ink with `rgba(69, 117, 243, 0.14)` wash.
* **Disputed / Nuanced (`DISPUTED`):** Warm Terracotta Ochre `#C26528` ink with `rgba(194, 101, 40, 0.14)` wash.
* **Misleading / False (`MISLEADING`):** Archival Crimson `#A63838` ink with `rgba(166, 56, 56, 0.14)` wash.
* **Unverified (`UNVERIFIED`):** Sepia Slate `#6E5D52` ink with `rgba(110, 93, 82, 0.12)` wash.

---

## 3. Paper Texture & Screen Filter Implementation

To make the entire browser screen feel like physical paper rather than a flat digital canvas, apply a **three-layer surface stack**:

1. **Base Warm Parchment Gradient:** Subtle radial warmth from center (`#F7F1E6`) to slightly aged edges (`#EDE2CE`).
2. **Global SVG Fractal Grain Overlay:** A fixed, full-screen `pointer-events: none` layer using SVG `feTurbulence` at `z-index: 9999` with `mix-blend-mode: multiply` and `opacity: 0.04` so every button, card, and image inherits real paper fiber texture.
3. **Ruled Index-Card Lines & Double Borders:** Cards use a `1px solid` outer border paired with an inset `3px` offset hairline (`outline` or inner frame) reminiscent of 19th-century library catalog cards.

### Reference CSS (`index.css`)
```css
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,600;0,700;1,600&family=Instrument+Serif:ital@0;1&family=JetBrains+Mono:wght@400;500;600&family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,500;1,6..72,400&display=swap');

:root {
  --bg-paper: #F4EDE1;
  --bg-paper-raised: #FAF5EC;
  --bg-paper-deep: #E6DAC4;
  --bg-walnut: #2B1E16;
  --ink-mahogany: #3D281D;
  --ink-umber: #5E4333;
  --ink-sepia: #8C6F5A;
  --border-brass: #B89B72;
  --accent-royal: #4575F3;
  --accent-aqua: #5BD0BB;
  --accent-aqua-deep: #1F8A77;
}

body {
  background-color: var(--bg-paper);
  background-image:
    radial-gradient(circle at 50% 20%, rgba(255, 252, 245, 0.65) 0%, rgba(230, 218, 196, 0.45) 100%),
    repeating-linear-gradient(
      to bottom,
      transparent 0px,
      transparent 31px,
      rgba(140, 111, 90, 0.05) 32px
    );
  color: var(--ink-umber);
  font-family: 'Newsreader', Georgia, serif;
  -webkit-font-smoothing: antialiased;
}

/* Global Paper Grain Overlay */
.paper-grain-overlay {
  position: fixed;
  inset: 0;
  width: 100vw;
  height: 100vh;
  pointer-events: none;
  z-index: 9999;
  opacity: 0.045;
  mix-blend-mode: multiply;
  background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 200 200' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='paperNoise'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.85' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23paperNoise)' opacity='0.9'/%3E%3C/svg%3E");
}

/* Archival Specimen Card */
.specimen-card {
  background: linear-gradient(180deg, #FAF5EC 0%, #F3EBDD 100%);
  border: 1px solid rgba(61, 40, 29, 0.22);
  box-shadow:
    0 1px 0 rgba(255, 255, 255, 0.8) inset,
    0 4px 14px -4px rgba(43, 30, 22, 0.12),
    0 1px 3px rgba(43, 30, 22, 0.08);
  transition: transform 280ms cubic-bezier(0.22, 1, 0.36, 1),
              box-shadow 280ms cubic-bezier(0.22, 1, 0.36, 1),
              border-color 220ms ease;
}

.specimen-card:hover {
  transform: translateY(-4px) rotate(-0.25deg);
  box-shadow:
    0 1px 0 rgba(255, 255, 255, 0.9) inset,
    0 14px 28px -8px rgba(43, 30, 22, 0.18),
    0 4px 10px -2px rgba(43, 30, 22, 0.1);
}

/* Rubber Stamp Verdict Badge */
.archival-stamp {
  font-family: 'JetBrains Mono', monospace;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  border: 1.5px solid currentColor;
  border-radius: 3px;
  padding: 2px 8px;
  transform: rotate(-1.5deg);
  box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.35) inset;
}
```

---

## 4. Typography Hierarchy

| Role | Font Family | Weight & Style | Size / Tracking | Usage |
| :--- | :--- | :--- | :--- | :--- |
| **Brand Wordmark** | `Instrument Serif` | `400` Regular | `2rem` / `+0.04em` | Top header `KATALOG` title |
| **Specimen Headline** | `Cormorant Garamond` | `700` Bold | `1.5rem–2.25rem` / `-0.01em` | Card titles & Specimen Sheet headers |
| **Section Subheads** | `Instrument Serif` | `400` Italic | `1.25rem` / `0em` | *"Mental Model"*, *"Claim Audit"*, *"Missing Context"* |
| **Editorial Body** | `Newsreader` | `400` Regular | `1rem–1.0625rem` / `1.65` leading | Explanations, evidence summaries, quotes |
| **Library Metadata** | `JetBrains Mono` | `500` Medium | `0.75rem` / `+0.08em` uppercase | Call numbers (`KAT-019`), source badges, domain tags |

---

## 5. Signature UI Components & Motifs

### 5.1 Top Walnut Library Header (`#2B1E16`)
* Styled like the carved oak cornice of a European reading room.
* Bottom border features a `2px` brass-and-aqua gradient hairline (`linear-gradient(90deg, #B89B72, #4575F3, #5BD0BB, #B89B72)`).
* Houses the **KATALOG** emblem, live archive counter (`14 SPECIMENS INDEXED`), and quick filter tabs.

### 5.2 The Brass & Parchment Intake Desk
* Framed with an inner double-ruled border (`border: 1px solid #B89B72` + inner `4px` margin rule).
* **Mode Toggle:** Tactile mechanical switch between:
  * **Explain Mode:** Illuminates in **Royal Blue (`#4575F3`)** with crisp white/parchment typography.
  * **Verify Mode:** Illuminates in **Aqua / Teal (`#5BD0BB`)** with deep walnut `#2B1E16` ink for maximum legibility.
* **ElevenLabs Voice Microphone:** Circular brass-ringed button that pulses with an **Aqua (`#5BD0BB`)** concentric ripple while recording speech-to-text.

### 5.3 Index Cards & Folder Tabs
* Every card in the catalog grid features a **top file-folder tab strip** (`4px` height):
  * Solid **Royal Blue (`#4575F3`)** for *Explain* specimens.
  * Solid **Aqua (`#5BD0BB`)** for *Verify* dossiers.
* Bottom-left features a circular **Library Hole-Punch Motif** (`8px` recessed walnut-tinted circle with subtle inner shadow), reinforcing the physical library card metaphor.
* Bottom-right houses the **ElevenLabs Archivist Audio Trigger**—a compact pill with an animated 4-bar Aqua waveform when playing.

### 5.4 Inline Citations as Encyclopedia Footnotes
* Citations inside explanations and claim verdicts appear as superscript Royal Blue pills (`[1]`, `[2]`) that smoothly scroll to or highlight the corresponding source card in the Specimen Sheet footer.

---

### 5.5 Public books and the compact reader

Display the privacy hint beside both intake forms: **Books and follow-ups are public. Never share personal information about yourself or anyone else.** A published book keeps its original date. The reader labels reused books and offers Explain/Verify and a Standard/Scholarly research depth selector for new follow-ups. The final Sources pages show the available publication details and label abstract-only evidence.

Use **Follow up** in the contents. Keep related books ahead of this section and sources after the expanded answer. Inline citation pills navigate to the corresponding remapped source. PDF export preserves this order. A drift prompt keeps the draft editable and offers **Start a new book** and **Revise question**.

The Chrome panel uses the single-page reader and compact intake. Keep keyboard navigation, labeled inputs, and clickable references usable at panel width. [Screenshot gallery](../README.md#screenshots).

## 6. Motion & Micro-Interaction Choreography

* **Card Entrance (`cardSlideIn`):** Newly generated cards enter with a subtle downward settle (`translateY(-12px) scale(0.985)` → `translateY(0) scale(1)`) over `380ms cubic-bezier(0.22, 1, 0.36, 1)`.
* **Verdict Stamp Slam (`stampPress`):** When a fact-check completes, the verdict stamp scales from `1.28` down to `1.0` with a `-1.5deg` tilt over `240ms cubic-bezier(0.34, 1.56, 0.64, 1)`, mimicking an inked rubber stamp hitting paper.
* **Specimen Sheet Drawer:** Opens from the right with a warm walnut backdrop blur (`backdrop-filter: blur(4px)`, `rgba(43, 30, 22, 0.45)`) and smooth `320ms` slide-in.
* **Indexing Loading State:** Replaces generic spinners with a rotating brass compass/astrolabe icon and step-by-step archival status text (*"01. Extracting claims from source… 02. Consulting Tavily archives… 03. Binding Specimen Card…"*).
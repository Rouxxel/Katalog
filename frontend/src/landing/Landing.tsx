import { useEffect, useRef } from "react";
import type { VerdictStatus } from "../api/types.ts";
import { VerdictStamp } from "../components/cards/VerdictStamp.tsx";
import "./Landing.css";

export const LANDING_TITLE = "Katalog — Check the claim before you share it";
const APP_TITLE = "Katalog";

const PROBLEMS = [
  {
    title: "Articles written in seconds",
    body: "A fluent, confident, completely invented news story now takes a few seconds to produce. Polish no longer signals care.",
  },
  {
    title: "Voices that were never spoken",
    body: "A short recording is enough to clone a voice. A clip that sounds like someone you trust may not come from them.",
  },
  {
    title: "Images that never happened",
    body: "In May 2023 an AI-generated photo of an explosion near the Pentagon spread online and briefly moved markets before it was debunked.",
  },
];

const STEPS = [
  { title: "Bring a source", body: "Paste text or a link, or upload a file, an image or a voice note." },
  { title: "Choose Explain or Verify", body: "Understand it, or put its claims on trial." },
  { title: "Katalog reads, searches and weighs", body: "The evidence is gathered live, and you watch it happen." },
  { title: "A cited card is filed", body: "The result joins your catalogue, ready to reopen any time." },
];

const FEATURES = [
  {
    title: "Fact-checks",
    body: "A verdict stamp and a claim-by-claim audit, each claim weighed against the sources found.",
  },
  {
    title: "Explanations",
    body: "The essence in a line, a mental model to hold it by, then a deep dive when you want one.",
  },
  {
    title: "Every input",
    body: "Text, web articles, YouTube, PDF and DOCX, images and voice. Add an optional note with a question or context.",
  },
  {
    title: "Citations you can follow",
    body: "Numbered references on every card that open the original source.",
  },
  {
    title: "Listen and dictate",
    body: "Have the Archivist read a card aloud, or speak your request instead of typing it.",
  },
  { title: "Export to PDF", body: "Take any card with you as a clean, printable document." },
  {
    title: "Library memory",
    body: "New cards reuse cited sources from related cards already on your shelves.",
  },
];

const VERDICTS: { verdict: VerdictStatus; gloss: string }[] = [
  { verdict: "VERIFIED", gloss: "The evidence supports it." },
  { verdict: "MOSTLY_ACCURATE", gloss: "Sound, with small caveats." },
  { verdict: "DISPUTED", gloss: "Sources disagree, or it depends." },
  { verdict: "MISLEADING", gloss: "Contradicted, or built to mislead." },
  { verdict: "UNVERIFIED", gloss: "Not enough evidence either way." },
];

const TECH = [
  "FastAPI",
  "Python",
  "Nebius Token Factory (Qwen3 30B and Nemotron VL)",
  "Tavily search & extract",
  "ElevenLabs speech",
  "Server-sent events",
  "SQLite",
  "React",
  "TypeScript",
  "Vite",
  "Tailwind",
];

/** Fades sections in as they scroll into view. Content stays visible without IntersectionObserver. */
function useRevealOnScroll() {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const targets = Array.from(el.querySelectorAll<HTMLElement>("[data-reveal]"));
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        }
      },
      { threshold: 0.12 },
    );
    el.classList.add("reveal-ready");
    targets.forEach((t) => observer.observe(t));
    return () => observer.disconnect();
  }, []);
  return ref;
}

export default function Landing() {
  const rootRef = useRevealOnScroll();

  useEffect(() => {
    document.title = LANDING_TITLE;
    return () => {
      document.title = APP_TITLE;
    };
  }, []);

  return (
    <div className="landing" ref={rootRef}>
      <a className="landing-skip" href="#main">
        Skip to content
      </a>
      <header className="landing-bar">
        <div className="landing-bar-inner">
          <a className="landing-brand" href="/">
            <img src="/images/katalog_logo.png" alt="" width={32} height={32} />
            <span className="landing-wordmark">KATALOG</span>
          </a>
          <nav className="landing-nav" aria-label="Sections">
            <a href="#how">How it works</a>
            <a href="#features">Features</a>
            <a href="#stack">Under the hood</a>
          </nav>
          <a className="landing-btn landing-btn-small" href="/app">
            Open the catalogue
          </a>
        </div>
      </header>

      <main id="main">
        <section className="landing-hero" aria-labelledby="hero-title">
          <div className="landing-hero-inner">
            <img
              className="landing-seal"
              src="/images/katalog_logo.png"
              alt="Katalog seal"
              width={96}
              height={96}
            />
            <p className="landing-eyebrow">Archivum // Veritas</p>
            <h1 id="hero-title">Check the claim before you share it.</h1>
            <p className="landing-lede">
              Katalog explains or fact-checks anything you bring it, then files the result as a cited
              specimen card in a catalogue of your own. A sunlit reading room for every claim.
            </p>
            <div className="landing-cta-row">
              <a className="landing-btn" href="/app">
                Open the catalogue
              </a>
              <a className="landing-btn landing-btn-ghost" href="#how">
                See how it works
              </a>
            </div>
          </div>
        </section>

        <section className="landing-section" aria-labelledby="problem-title">
          <div className="landing-wrap">
            <p className="landing-kicker">The problem</p>
            <h2 id="problem-title">Anything can look true now.</h2>
            <div className="landing-grid landing-grid-3">
              {PROBLEMS.map((p) => (
                <article className="landing-card" key={p.title} data-reveal>
                  <h3>{p.title}</h3>
                  <p>{p.body}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="landing-section landing-section-deep" id="how" aria-labelledby="how-title">
          <div className="landing-wrap">
            <p className="landing-kicker">How it works</p>
            <h2 id="how-title">From a doubtful claim to a filed card.</h2>
            <ol className="landing-steps">
              {STEPS.map((s, i) => (
                <li className="landing-step" key={s.title} data-reveal>
                  <span className="landing-step-num" aria-hidden="true">
                    {i + 1}
                  </span>
                  <h3>{s.title}</h3>
                  <p>{s.body}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="landing-section" id="features" aria-labelledby="features-title">
          <div className="landing-wrap">
            <p className="landing-kicker">Features</p>
            <h2 id="features-title">Everything a careful reader needs.</h2>
            <div className="landing-grid landing-grid-features">
              {FEATURES.map((f) => (
                <article className="landing-card landing-card-feature" key={f.title} data-reveal>
                  <h3>{f.title}</h3>
                  <p>{f.body}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="landing-section landing-section-deep" aria-labelledby="verdicts-title">
          <div className="landing-wrap">
            <p className="landing-kicker">The verdict scale</p>
            <h2 id="verdicts-title">Five stamps, plainly worded.</h2>
            <ul className="landing-verdicts">
              {VERDICTS.map((v) => (
                <li key={v.verdict} data-reveal>
                  <VerdictStamp verdict={v.verdict} />
                  <span>{v.gloss}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="landing-section" id="stack" aria-labelledby="stack-title">
          <div className="landing-wrap">
            <p className="landing-kicker">Under the hood</p>
            <h2 id="stack-title">Built from open, inspectable parts.</h2>
            <ul className="landing-chips">
              {TECH.map((t) => (
                <li key={t}>{t}</li>
              ))}
            </ul>
            <p className="landing-note">
              Links are read through Tavily, so the Katalog server never fetches arbitrary URLs.
            </p>
          </div>
        </section>

        <section className="landing-final" aria-labelledby="final-title">
          <div className="landing-wrap">
            <h2 id="final-title">Open the catalogue and check your first claim.</h2>
            <a className="landing-btn" href="/app">
              Open the catalogue
            </a>
          </div>
        </section>
      </main>

      <footer className="landing-footer">
        <p>Katalog · Archivum // Veritas</p>
      </footer>
    </div>
  );
}

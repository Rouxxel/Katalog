import { useCallback, useEffect, useRef, useState } from "react";
import { getCard, getHealth } from "./api/client.ts";
import type { CardMode, IntakeRequest, LibraryCard, LibraryFilters, ResearchDepth } from "./api/types.ts";
import { BookViewer } from "./components/book/BookViewer.tsx";
import { Bookshelf } from "./components/book/Bookshelf.tsx";
import { KindFilter } from "./components/book/KindFilter.tsx";
import { IntakeDesk } from "./components/intake/IntakeDesk.tsx";
import { Header } from "./components/layout/Header.tsx";
import PaperGrain from "./components/layout/PaperGrain.tsx";
import { FilterBar } from "./components/library/FilterBar.tsx";
import { IndexingProgress } from "./components/progress/IndexingProgress.tsx";
import { useJob } from "./hooks/useJob.ts";
import { useLibrary } from "./hooks/useLibrary.ts";
import { resolveRelated } from "./lib/related.ts";
import "./App.css";
import "./theme.css";

function setBookUrl(id: string | null) {
  const url = new URL(window.location.href);
  if (id) url.searchParams.set("book", id); else url.searchParams.delete("book");
  window.history.replaceState(null, "", url);
}

export default function App() {
  const [kindMode, setKindMode] = useState<CardMode | "all">("all");
  const [barFilters, setBarFilters] = useState({ source: "all", q: "" } as Pick<
    LibraryFilters,
    "source" | "q"
  >);
  const filters: LibraryFilters = { mode: kindMode, ...barFilters };


  const library = useLibrary(filters);
  const job = useJob();
  const { reset: resetJob, status: jobStatus, card: jobCard } = job;
  const { refresh: refreshLibrary } = library;
  const [draft, setDraft] = useState<{ question: string; mode: CardMode; depth: ResearchDepth; key: number } | null>(null);
  const [reused, setReused] = useState(false);

  const [jobMode, setJobMode] = useState<CardMode>("explain");
  const [newId, setNewId] = useState<string | undefined>(undefined);
  const [selected, setSelected] = useState<LibraryCard | null>(null);
  const [related, setRelated] = useState<{ forId: string; cards: LibraryCard[] } | null>(null);
  const [total, setTotal] = useState<number | null>(null);

  const cardsRef = useRef(library.cards);
  const openToken = useRef(0);

  useEffect(() => {
    cardsRef.current = library.cards;
  }, [library.cards]);


  useEffect(() => {
    let cancelled = false;
    getHealth()
      .then((health) => {
        if (!cancelled) setTotal(health.library_count);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [library.cards.length]);

  const loadRelated = useCallback((card: LibraryCard) => {
    const token = ++openToken.current;
    getCard(card.id)
      .then((detail) => resolveRelated(detail.related_ids, cardsRef.current, getCard, card.id))
      .then((cards) => {
        if (token === openToken.current) setRelated({ forId: card.id, cards });
      })
      .catch(() => undefined);
  }, []);

  const openCard = useCallback(
    (card: LibraryCard) => {
      setSelected(card);
      setReused(false);
      setBookUrl(card.id);
      loadRelated(card);
    },
    [loadRelated],
  );

  const closeSheet = useCallback(() => {
    openToken.current += 1;
    setSelected(null);
    setBookUrl(null);
  }, []);


  const [lastJob, setLastJob] = useState<LibraryCard | null>(null);
  if (jobCard !== lastJob) {
    setLastJob(jobCard);
    if (jobCard) {
      setSelected(jobCard);
      setNewId(jobCard.id);
      setReused(!!job.reused);
    }
  }
  useEffect(() => {
    if (jobStatus !== "done" || !jobCard) return;
    setBookUrl(jobCard.id);
    refreshLibrary();
    loadRelated(jobCard);
    resetJob();
  }, [jobStatus, jobCard, refreshLibrary, loadRelated, resetJob]);
  useEffect(() => {
    const id = new URL(window.location.href).searchParams.get("book");
    if (!id) return;
    let active = true;
    const token = openToken.current;
    getCard(id).then(({ card }) => { if (active && token === openToken.current) openCard(card); })
      .catch(() => { if (active && token === openToken.current) setBookUrl(null); });
    return () => { active = false; };
  }, [openCard]);
  const handleSubmit = (req: IntakeRequest) => {
    setJobMode(req.mode);
    void job.start(req);
  };

  const showProgress = jobStatus === "running" || jobStatus === "error";

  return (
    <>
      <PaperGrain />
      <Header count={total ?? 0} />
      {/* UI-only: decorative reading-room banner. No data or handlers here. */}
      <div className="kt-hero" aria-hidden="false">
        <img className="kt-hero-img" src="/images/long_room_library.jpg" alt="" />
        <div className="kt-hero-veil" />
        <div className="kt-hero-copy">
          <img className="kt-hero-seal" src="/images/katalog_logo.png" alt="Katalog seal: Archivum // Veritas" width={112} height={112} />
          <p className="kt-hero-kicker">Archivum &nbsp;//&nbsp; Veritas</p>
          <p className="kt-hero-title">
            A sunlit reading room for <em>every</em> claim.
          </p>
          <p className="kt-hero-sub">
            Bring a passage, an article, a video or a document. Our archivists explain it or fact-check it, and file it in the catalogue.
          </p>
        </div>
      </div>
      <div className="kt-glass-band" aria-hidden="true" />
      <main className="app-main">
        <section className="app-intake" aria-label="Add a specimen">
          <IntakeDesk key={draft?.key ?? 0} initialText={draft?.question} initialMode={draft?.mode} initialDepth={draft?.depth} onSubmit={handleSubmit} busy={jobStatus === "running"} />
        </section>

        {showProgress && (
          <div className="app-progress">
            <IndexingProgress mode={jobMode} steps={job.steps} error={job.error} />
            {jobStatus === "error" && (
              <button type="button" className="app-retry" onClick={resetJob}>
                Try again
              </button>
            )}
          </div>
        )}

        <section className="app-library" aria-label="Catalog">
          <div className="kt-section-head" aria-hidden="true">
            <span className="kt-section-numeral">II</span>
            <span className="kt-section-title">The Card Catalogue</span>
            <span className="kt-section-fleuron">❦</span>
          </div>
          <KindFilter mode={kindMode} onChange={setKindMode} />
          <FilterBar filters={filters} onChange={(next) => setBarFilters({ source: next.source, q: next.q })} />
          {library.error && (
            <p className="app-library-error" role="alert">
              {library.error}
            </p>
          )}
          <Bookshelf cards={library.cards} onOpen={openCard} newId={newId} filterKey={`${kindMode}|${barFilters.source}|${barFilters.q}`} />
          {library.more && <button className="app-retry" disabled={library.loading} onClick={library.loadMore}>Load more books</button>}
        </section>
      </main>
      <footer className="kt-colophon" aria-hidden="true">
        <span>❦</span> Katalog &middot; Archivum // Veritas &middot; Est. MMXXVI <span>❦</span>
      </footer>
      <BookViewer onPublished={refreshLibrary} reused={reused} onNewBook={(question, mode, depth) => {
        closeSheet();
        setDraft((prev) => ({ question, mode, depth, key: (prev?.key ?? 0) + 1 }));
        requestAnimationFrame(() => document.querySelector<HTMLTextAreaElement>(".app-intake textarea")?.focus());
      }} card={selected} related={related && selected && related.forId === selected.id ? related.cards : []} onClose={closeSheet} onOpenRelated={openCard} />
    </>
  );
}

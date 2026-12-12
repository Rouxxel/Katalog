// UI-only replacement for the SpecimenSheet drawer: same props, shows the card as a book.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import type { LibraryCard, ResearchDepth } from "../../api/types.ts";
import { listFollowups } from "../../api/client";
import { usePagedCards } from "../../hooks/useLibrary";
import { useJob } from "../../hooks/useJob";
import { FollowupSection } from "./FollowupSection";
import { citationMetadata } from "../../lib/bookCitations";
import { splitCitations } from "../../lib/cardText.ts";
import { downloadCardPdf } from "../../lib/cardPdf.ts";
import { Markdown } from "../../lib/markdown.tsx";
import { AudioPill } from "../cards/AudioPill.tsx";
import { CitationPill } from "../cards/CitationPill.tsx";
import { VerdictStamp } from "../cards/VerdictStamp.tsx";
import { buildPages, pageOfSource, tableOfContents } from "./bookPages.ts";
import type { BookPage } from "./bookPages.ts";
import "./Book.css";

interface BookViewerProps {
  card: LibraryCard | null;
  related: LibraryCard[];
  reused?: boolean;
  onNewBook?: (question: string, mode: LibraryCard["mode"], depth: ResearchDepth) => void;
  onPublished?: () => void;
  onClose: () => void;
  onOpenRelated: (card: LibraryCard) => void;
}

const FLIP_MS = 560;
const OPEN_MS = 900;
const FOCUSABLE = 'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

function reducedMotion(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function useNarrow(): boolean {
  const [narrow, setNarrow] = useState(() => typeof window !== "undefined" && window.innerWidth < 860);
  useEffect(() => {
    const onResize = () => setNarrow(window.innerWidth < 860);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);
  return narrow;
}

export function BookViewer(props: BookViewerProps) {
  if (!props.card) return null;
  return <OpenBook key={props.card.id} {...props} card={props.card} />;
}

type Slot = BookPage | { kind: "endpaper"; key: string } | { kind: "blank"; key: string };

function OpenBook({ card, related, onClose, onOpenRelated, onNewBook, onPublished, reused }: BookViewerProps & { card: LibraryCard }) {
  const narrow = useNarrow();
  const dialogRef = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);
  const [opening, setOpening] = useState(true);
  const [flip, setFlip] = useState<null | "next" | "prev">(null);
  const [highlight, setHighlight] = useState<number | null>(null);
  const [spread, setSpread] = useState(0);
  const flipTimer = useRef<number | null>(null);
  const [child, setChild] = useState<LibraryCard | null>(null);
  const [question, setQuestion] = useState("");
  const [mode, setMode] = useState(card.mode);
  const [depth, setDepth] = useState<ResearchDepth>("standard");
  const job = useJob();
  const load = useCallback((limit: number, offset: number) => listFollowups(card.id, limit, offset), [card.id]);
  const books = usePagedCards(load, 20);
  const refresh = books.refresh;
  const [lastJob, setLastJob] = useState<LibraryCard | null>(null);
  const [jumpTarget, setJumpTarget] = useState<"answer-title" | "followup" | null>(null);
  if (job.card && job.card !== lastJob) {
    setLastJob(job.card);
    setChild(job.card);
    setQuestion("");
    setJumpTarget("answer-title");
  }
  useEffect(() => {
    if (lastJob) { refresh(); onPublished?.(); }
  }, [lastJob, refresh, onPublished]);
  const pages = useMemo(() => buildPages(card, related.length > 0, child), [card, related.length, child]);
  const toc = useMemo(() => tableOfContents(pages), [pages]);

  // Wide: [endpaper, ...pages] in pairs. Narrow: one page at a time.
  const slots: Slot[] = useMemo(() => {
    if (narrow) return pages;
    const list: Slot[] = [{ kind: "endpaper", key: "endpaper" }, ...pages];
    if (list.length % 2) list.push({ kind: "blank", key: "blank" });
    return list;
  }, [pages, narrow]);
  const per = narrow ? 1 : 2;
  const lastSpread = Math.ceil(slots.length / per) - 1;

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    const t = window.setTimeout(() => setOpening(false), reducedMotion() ? 0 : OPEN_MS);
    return () => {
      window.clearTimeout(t);
      if (flipTimer.current !== null) window.clearTimeout(flipTimer.current);
    };
  }, []);

  const go = useCallback(
    (target: number) => {
      if (flip || target === spread || target < 0 || target > lastSpread) return;
      const dir = target > spread ? "next" : "prev";
      if (reducedMotion() || Math.abs(target - spread) > 1) {
        setSpread(target);
        return;
      }
      setFlip(dir);
      flipTimer.current = window.setTimeout(() => {
        setSpread(target);
        setFlip(null);
        flipTimer.current = null;
      }, FLIP_MS);
    },
    [flip, spread, lastSpread],
  );

  const goToPage = useCallback(
    (pageIndex: number) => {
      const slotIndex = narrow ? pageIndex : pageIndex + 1;
      go(Math.floor(slotIndex / per));
    },
    [go, narrow, per],
  );

  if (jumpTarget) {
    setJumpTarget(null);
    const index = pages.findIndex((p) => p.key === jumpTarget);
    if (index !== -1) setSpread(Math.floor((index + (narrow ? 0 : 1)) / per));
  } else if (spread > lastSpread) {
    setSpread(lastSpread);
  }

  const goToSource = useCallback(
    (id: number) => {
      const p = pageOfSource(pages, id);
      if (p < 0) return;
      goToPage(p);
      setHighlight(id);
      window.setTimeout(() => setHighlight(null), 1800);
    },
    [pages, goToPage],
  );

  const goRef = useRef({ go, spread });
  useEffect(() => {
    goRef.current = { go, spread };
  }, [go, spread]);

  useEffect(() => {
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    dialogRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseRef.current();
      } else if (event.target instanceof HTMLElement && event.target.closest("textarea, input, select") && event.key !== "Tab") {
        return;
      } else if (event.key === "ArrowRight") {
        goRef.current.go(goRef.current.spread + 1);
      } else if (event.key === "ArrowLeft") {
        goRef.current.go(goRef.current.spread - 1);
      } else if (event.key === "Tab" && dialogRef.current) {
        const items = Array.from(dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE));
        const first = items[0];
        const last = items[items.length - 1];
        if (!first || !last) return;
        if (event.shiftKey && (document.activeElement === first || document.activeElement === dialogRef.current)) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      previous?.focus();
    };
  }, []);

  const text = (value: string): ReactNode =>
    splitCitations(value).map((seg, i) =>
      seg.type === "text" ? <span key={i}>{seg.text}</span> : <CitationPill key={i} id={seg.id} onClick={goToSource} />,
    );

  const md = (value: string): ReactNode => <Markdown text={value} renderText={text} />;

  const pageNumber = (slot: Slot) => {
    const i = pages.indexOf(slot as BookPage);
    return i >= 0 ? i + 1 : null;
  };

  const prevDisabled = spread === 0 || !!flip;
  const nextDisabled = spread === lastSpread || !!flip;
  const spreadLabel = narrow ? `Page ${spread + 1} of ${pages.length}` : `Spread ${spread + 1} of ${lastSpread + 1}`;

  const renderSlot = (slot: Slot | undefined, side: "left" | "right" | "single", controls = false) => {
    const n = slot ? pageNumber(slot) : null;
    const foot = controls ? (
      <div className="book-page-foot">
        {side !== "right" ? (
          <button type="button" className="book-page-nav book-page-prev" aria-label="Previous page" title={spreadLabel} disabled={prevDisabled} onClick={() => go(spread - 1)}>
            {"\u2039 Prev"}
          </button>
        ) : <span />}
        {n !== null ? <span className="book-folio">{`\u2014 ${n} \u2014`}</span> : <span />}
        {side !== "left" ? (
          <button type="button" className="book-page-nav book-page-next" aria-label="Next page" title={spreadLabel} disabled={nextDisabled} onClick={() => go(spread + 1)}>
            {"Next \u203A"}
          </button>
        ) : <span />}
      </div>
    ) : n !== null ? (
      <div className="book-page-foot"><span /><span className="book-folio">{`\u2014 ${n} \u2014`}</span><span /></div>
    ) : null;
    if (!slot) return <div className={`book-page book-page-${side} book-page-blank`}>{foot}</div>;
    return (
      <div className={`book-page book-page-${side} book-page-${slot.kind}`}>
        <div className="book-page-inner">{renderContent(slot)}</div>
        {foot}
      </div>
    );
  };
  const titleId = `book-title-${card.id}`;

  const renderContent = (slot: Slot): ReactNode => {
    switch (slot.kind) {
      case "endpaper":
        return (
          <div className="book-endpaper">
            <span className="book-ex-libris">Ex Libris</span>
            <span className="book-endpaper-mark">❦</span>
            <span className="book-endpaper-call">{card.call_number}</span>
            <span className="book-endpaper-label">{card.mode === "verify" ? "A Fact-Check Dossier" : "An Explanation"}</span>
          </div>
        );
      case "blank":
        return <div className="book-endpaper book-endpaper-quiet"><span className="book-endpaper-mark">❦</span></div>;
      case "toc":
        return (
          <>
            <h3 className="book-heading">Contents</h3>
            <ol className="book-toc">
              {toc.map((entry) => (
                <li key={entry.heading}>
                  <button type="button" onClick={() => goToPage(entry.page - 1)}>
                    <span>{entry.heading}</span>
                    <span className="book-toc-dots" aria-hidden="true" />
                    <span className="book-toc-num">{entry.page}</span>
                  </button>
                </li>
              ))}
            </ol>
            {card.tags.length > 0 && (
              <ul className="book-tags">
                {card.tags.map((t) => <li key={t}>{t}</li>)}
              </ul>
            )}
          </>
        );
      case "title": {
        const card = slot.card;
        return (
          <>
            <p className="book-kicker">{card.call_number} · {card.source_type} · {card.source_label}</p>
            <h2 className="book-title">{card.title}</h2>
            <p className="book-kicker">{new Date(card.created_at).toLocaleDateString()}{card.research_depth === "scholarly" && " ? Scholarly research"}</p>
            <div className="book-essence">{md(card.summary)}</div>
            {slot.verdict && (
              <div className="book-verdict">
                <span className="book-subhead">Overall Verdict</span>
                <VerdictStamp verdict={slot.verdict} animate />
                {slot.note && <div className="book-verdict-note">{md(slot.note)}</div>}
              </div>
            )}
          </>
        );
      }
      case "prose":
        return (
          <section className={slot.accent ? "book-accent" : undefined}>
            <h3 className="book-heading">{slot.heading}{slot.cont && <em> (continued)</em>}</h3>
            <div className="book-prose">{md(slot.text)}</div>
          </section>
        );
      case "claims":
        return (
          <>
            <h3 className="book-heading">Claim Audit{slot.cont && <em> (continued)</em>}</h3>
            <ol className="book-claims">
              {slot.claims.map(({ claim, n }) => (
                <li key={n}>
                  <span className="book-claim-n">{n}</span>
                  <div className="book-claim-text">{md(claim.claim)}</div>
                  <VerdictStamp verdict={claim.verdict} />
                  <div className="book-claim-expl">
                    {md(claim.explanation)}
                    {claim.citation_ids.length > 0 && (
                      <p className="book-claim-cites">
                        {claim.citation_ids.map((id) => <CitationPill key={id} id={id} onClick={goToSource} />)}
                      </p>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          </>
        );
      case "sources":
        return (
          <>
            <h3 className="book-heading">Sources{slot.cont && <em> (continued)</em>}</h3>
            {slot.sources.length === 0 ? (
              <p className="book-prose">No sources cited.</p>
            ) : (
              <ul className="book-sources">
                {slot.sources.map((s) => {
                  const metadata = citationMetadata(s);
                  return (
                    <li key={s.id} className={highlight === s.id ? "book-source-highlight" : undefined}>
                      <span className="book-source-num">[{s.id}]</span>
                      <div>
                        <a href={s.url} target="_blank" rel="noopener noreferrer">{s.title}</a>
                        <div className="book-source-domain">{s.domain}</div>
                        {metadata.length > 0 && <div className="book-source-metadata">{metadata.join(" ? ")}</div>}
                        <p className="book-source-snippet">{s.snippet}</p>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </>
        );
      case "followup":
        return <FollowupSection mode={mode} setMode={setMode} depth={depth} setDepth={setDepth} question={question} setQuestion={setQuestion}
          context={child} select={(value) => {
            setChild(value);
            setJumpTarget(value ? "answer-title" : "followup");
          }}
          books={books} job={job} submit={() => void job.followup(card.id, {
            question: question.trim(), mode, ...(depth === "scholarly" ? { research_depth: depth } : {}),
            ...(child && { context_card_id: child.id }),
          })} newBook={onNewBook && (() => onNewBook(question, mode, depth))} />;
      case "related":
        return (
          <>
            <h3 className="book-heading">Related Specimens</h3>
            <ul className="book-related">
              {related.map((item) => (
                <li key={item.id}>
                  <button type="button" onClick={() => onOpenRelated(item)}>
                    <span className={`book-related-spine spine-${item.mode === "verify" ? "aqua" : "royal"}`} />
                    <span className="book-related-call">{item.call_number}</span>
                    <span>{item.title}</span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        );
    }
  };

  const at = (i: number) => slots[i];
  const base = spread * per;
  let stage: ReactNode;
  if (narrow) {
    const target = flip === "next" ? spread + 1 : flip === "prev" ? spread - 1 : spread;
    stage = (
      <div className="book-stage book-stage-single">
        <div key={target} className="book-single">
          {renderSlot(at(target), "single", true)}
        </div>
        {flip && (
          <div className={`book-single-leaf book-single-leaf-${flip}`} aria-hidden="true">
            {renderSlot(at(spread), "single")}
          </div>
        )}
      </div>
    );
  } else {
    const leftSlot = flip === "prev" ? at(base - 2) : at(base);
    const rightSlot = flip === "next" ? at(base + 3) : at(base + 1);
    stage = (
      <div className="book-stage">
        {renderSlot(leftSlot, "left", true)}
        {renderSlot(rightSlot, "right", true)}
        <div className="book-gutter" aria-hidden="true" />
        {flip === "next" && (
          <div className="book-leaf book-leaf-next" aria-hidden="true">
            <div className="book-leaf-face book-leaf-front">{renderSlot(at(base + 1), "right")}</div>
            <div className="book-leaf-face book-leaf-back">{renderSlot(at(base + 2), "left")}</div>
          </div>
        )}
        {flip === "prev" && (
          <div className="book-leaf book-leaf-prev" aria-hidden="true">
            <div className="book-leaf-face book-leaf-front">{renderSlot(at(base), "left")}</div>
            <div className="book-leaf-face book-leaf-back">{renderSlot(at(base - 1), "right")}</div>
          </div>
        )}
        {opening && (
          <div className="book-leaf book-leaf-cover" aria-hidden="true">
            <div className={`book-leaf-face book-leaf-front book-cover-face cover-${card.mode}`}>
              <span className="book-cover-call">{card.call_number}</span>
              <span className="book-cover-title">{card.title}</span>
              <span className="book-cover-mark">❦</span>
            </div>
            <div className="book-leaf-face book-leaf-back book-cover-inside" />
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="book-root">
      <div className="drawer-backdrop book-backdrop" data-testid="sheet-backdrop" onClick={onClose} />
      <div
        ref={dialogRef}
        className={`book-dialog book-${card.mode}${opening ? " book-opening" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
      >
        <div className="book-toolbar">
          <span className="book-toolbar-call">{card.call_number}</span>
          <span className="book-toolbar-title">{card.title}</span>
          {(reused || job.reused) && <span role="status" className="book-kicker">Existing book reused</span>}
          <AudioPill card={card} />
          <button type="button" className="book-export" aria-label="Export as PDF" title="Download this card as a PDF" onClick={() => child ? downloadCardPdf(card, child) : downloadCardPdf(card)}>PDF</button>
          <button type="button" className="book-close" aria-label="Close" onClick={onClose}>×</button>
        </div>
        <div className="book-body">
          {stage}
        </div>
        <span className="book-sr" role="status">{spreadLabel}</span>
        {/* Hidden title so the dialog name exists even before the title page is shown. */}
        <h2 id={titleId} className="book-sr">{card.title}</h2>
      </div>
    </div>
  );
}

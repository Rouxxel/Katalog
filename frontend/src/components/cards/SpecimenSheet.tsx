import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import type { LibraryCard } from "../../api/types.ts";
import { splitCitations } from "../../lib/cardText.ts";
import { AudioPill } from "./AudioPill.tsx";
import { CitationPill } from "./CitationPill.tsx";
import { VerdictStamp } from "./VerdictStamp.tsx";
import "./Cards.css";
import "./SpecimenSheet.css";

interface SpecimenSheetProps {
  card: LibraryCard | null;
  related: LibraryCard[];
  onClose: () => void;
  onOpenRelated: (card: LibraryCard) => void;
}

const HIGHLIGHT_MS = 1500;
const FOCUSABLE =
  'a[href], button:not([disabled]), textarea, input, select, [tabindex]:not([tabindex="-1"])';

const SNIPPET_CLAMP_CHARS = 240;

function SourceSnippet({ snippet }: { snippet: string }) {
  const [expanded, setExpanded] = useState(false);
  const long = snippet.length > SNIPPET_CLAMP_CHARS;
  const clamped = long && !expanded;
  return (
    <>
      <p className={`sheet-source-snippet${clamped ? " sheet-source-snippet-clamped" : ""}`}>{snippet}</p>
      {long && (
        <button
          type="button"
          className="sheet-source-toggle"
          aria-expanded={expanded}
          onClick={() => setExpanded((value) => !value)}
        >
          {expanded ? "Show less" : "Show more"}
        </button>
      )}
    </>
  );
}

export function SpecimenSheet({ card, related, onClose, onOpenRelated }: SpecimenSheetProps) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const onCloseRef = useRef(onClose);
  const timerRef = useRef<number | undefined>(undefined);
  const [highlighted, setHighlighted] = useState<{ cardId: string; id: number } | null>(null);
  const isOpen = card !== null;
  const cardIdRef = useRef<string | undefined>(card?.id);

  useEffect(() => {
    onCloseRef.current = onClose;
    cardIdRef.current = card?.id;
  }, [onClose, card?.id]);

  useEffect(() => {
    if (!isOpen) return;
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    dialogRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseRef.current();
        return;
      }
      if (event.key !== "Tab" || !dialogRef.current) return;
      const items = Array.from(dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE));
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      const active = document.activeElement;
      if (event.shiftKey && (active === first || active === dialogRef.current)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      previous?.focus();
    };
  }, [isOpen]);

  useEffect(() => {
    return () => window.clearTimeout(timerRef.current);
  }, []);

  const goToSource = useCallback((id: number) => {
    const target = document.getElementById(`source-${id}`);
    if (!target) return;
    target.scrollIntoView({ behavior: "smooth", block: "center" });
    if (cardIdRef.current) setHighlighted({ cardId: cardIdRef.current, id });
    window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => setHighlighted(null), HIGHLIGHT_MS);
  }, []);

  if (!card) return null;

  const renderText = (text: string): ReactNode =>
    splitCitations(text).map((segment, index) =>
      segment.type === "text" ? (
        <span key={index}>{segment.text}</span>
      ) : (
        <CitationPill key={index} id={segment.id} onClick={goToSource} />
      ),
    );

  const sections = card.explanation_sections;
  const report = card.verification_report;
  const titleId = `sheet-title-${card.id}`;

  return (
    <div className="sheet-root">
      <div className="drawer-backdrop sheet-backdrop" data-testid="sheet-backdrop" onClick={onClose} />
      <div
        ref={dialogRef}
        className="drawer-enter sheet-panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
      >
        <div
          className={`sheet-tab ${card.mode === "verify" ? "sheet-tab-verify" : "sheet-tab-explain"}`}
        />
        <header className="sheet-header">
          <div className="sheet-meta">
            <span>{card.call_number}</span>
            <span>{card.source_type}</span>
          </div>
          <div className="sheet-header-actions">
            <div className="sheet-audio-slot" data-slot="audio">
              <AudioPill key={card.id} card={card} />
            </div>
            <button type="button" className="sheet-close" aria-label="Close" onClick={onClose}>
              ×
            </button>
          </div>
        </header>

        <div className="sheet-scroll">
          <h2 id={titleId} className="sheet-title">
            {card.title}
          </h2>
          <p className="sheet-source-label">{card.source_label}</p>
          <p className="sheet-essence">{renderText(card.summary)}</p>

          {card.mode === "explain" && sections && (
            <>
              <section className="sheet-section">
                <h3 className="sheet-subhead">Mental Model</h3>
                <p>{renderText(sections.mental_model)}</p>
              </section>
              <section className="sheet-section">
                <h3 className="sheet-subhead">Deep Dive</h3>
                <p>{renderText(sections.deep_dive)}</p>
              </section>
              <section className="sheet-section">
                <h3 className="sheet-subhead">What Most People Miss</h3>
                <p>{renderText(sections.nuances_and_misconceptions)}</p>
              </section>
              <section className="sheet-section sheet-curiosity">
                <h3 className="sheet-subhead">Curiosity Thread</h3>
                <p>{renderText(sections.curiosity_prompt)}</p>
              </section>
            </>
          )}

          {card.mode === "verify" && report && (
            <>
              <section className="sheet-section">
                <h3 className="sheet-subhead">Overall Verdict</h3>
                <VerdictStamp verdict={report.overall_verdict} animate />
                <p>{renderText(report.confidence_note)}</p>
              </section>
              <section className="sheet-section">
                <h3 className="sheet-subhead">Claim Audit</h3>
                <ol className="sheet-claims">
                  {report.claims.map((claim, index) => (
                    <li key={index} className="sheet-claim">
                      <p className="sheet-claim-text">{claim.claim}</p>
                      <VerdictStamp verdict={claim.verdict} />
                      <p>
                        {renderText(claim.explanation)}
                        {claim.citation_ids.map((id) => (
                          <CitationPill key={id} id={id} onClick={goToSource} />
                        ))}
                      </p>
                    </li>
                  ))}
                </ol>
              </section>
              <section className="sheet-section">
                <h3 className="sheet-subhead">Missing Context</h3>
                <p>{renderText(report.missing_context)}</p>
              </section>
            </>
          )}

          {card.citations.length > 0 && (
            <footer key={card.id} className="sheet-sources">
              <h3 className="sheet-subhead">Sources</h3>
              <ul className="sheet-source-list">
                {card.citations.map((source) => (
                  <li
                    key={source.id}
                    id={`source-${source.id}`}
                    className={`sheet-source${highlighted?.cardId === card.id && highlighted.id === source.id ? " sheet-source-highlight" : ""}`}
                  >
                    <span className="sheet-source-num">[{source.id}]</span>
                    <div>
                      <a href={source.url} target="_blank" rel="noopener noreferrer">
                        {source.title}
                      </a>
                      <div className="sheet-source-domain">{source.domain}</div>
                      <SourceSnippet snippet={source.snippet} />
                    </div>
                  </li>
                ))}
              </ul>
            </footer>
          )}

          {related.length > 0 && (
            <section className="sheet-related">
              <h3 className="sheet-subhead">Related specimens</h3>
              <ul className="sheet-related-list">
                {related.map((item) => (
                  <li key={item.id}>
                    <button type="button" className="sheet-related-item" onClick={() => onOpenRelated(item)}>
                      <span
                        className={`sheet-related-tab ${item.mode === "verify" ? "sheet-tab-verify" : "sheet-tab-explain"}`}
                        data-testid="related-tab"
                      />
                      <span className="sheet-related-call">{item.call_number}</span>
                      <span className="sheet-related-title">{item.title}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}

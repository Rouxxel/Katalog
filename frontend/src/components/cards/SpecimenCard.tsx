import type { KeyboardEvent } from "react";
import type { LibraryCard } from "../../api/types.ts";
import { splitCitations } from "../../lib/cardText.ts";
import { AudioPill } from "./AudioPill.tsx";
import { CitationPill } from "./CitationPill.tsx";
import { VerdictStamp } from "./VerdictStamp.tsx";
import "./Cards.css";

interface SpecimenCardProps {
  card: LibraryCard;
  onOpen: (card: LibraryCard) => void;
  isNew?: boolean;
  /** Hide the listen button and the footer row it sits in; the pulled-book cover shows it only once the book is open. */
  showAudio?: boolean;
}

export function SpecimenCard({ card, onOpen, isNew = false, showAudio = true }: SpecimenCardProps) {
  const classes = ["specimen-card", "specimen-card-body"];
  if (isNew) classes.push("card-enter");

  const handleKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if (event.target !== event.currentTarget) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onOpen(card);
    }
  };

  const verdict = card.mode === "verify" ? card.verification_report?.overall_verdict : undefined;

  return (
    <article
      className={classes.join(" ")}
      role="button"
      tabIndex={0}
      aria-label={card.title}
      onClick={() => onOpen(card)}
      onKeyDown={handleKeyDown}
    >
      <div
        className={`specimen-tab ${card.mode === "verify" ? "specimen-tab-verify" : "specimen-tab-explain"}`}
        data-testid="folder-tab"
      />
      <div className="specimen-content">
        <div className="specimen-meta">
          <span>{card.call_number}</span>
          <span>{card.source_type}</span>
        </div>
        <h3 className="specimen-title">{card.title}</h3>
        <p className="specimen-summary">
          {splitCitations(card.summary).map((segment, index) =>
            segment.type === "text" ? (
              <span key={index}>{segment.text}</span>
            ) : (
              <CitationPill key={index} id={segment.id} />
            ),
          )}
        </p>
        {card.tags.length > 0 && (
          <ul className="specimen-tags">
            {card.tags.map((tag) => (
              <li key={tag}>{tag}</li>
            ))}
          </ul>
        )}
        {verdict && (
          <div className="specimen-stamp">
            <VerdictStamp verdict={verdict} animate={isNew} />
          </div>
        )}
      </div>
      {showAudio && (
        <div className="specimen-footer">
          <span className="specimen-hole-punch" aria-hidden="true" />
          <div className="specimen-audio-slot" data-slot="audio">
            <AudioPill card={card} />
          </div>
        </div>
      )}
    </article>
  );
}

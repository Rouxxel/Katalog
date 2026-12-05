// UI-only: shows library cards as book spines; a pulled book shows its cover (the catalog card).
import { useState } from "react";
import type { CSSProperties } from "react";
import type { LibraryCard } from "../../api/types.ts";
import { SpecimenCard } from "../cards/SpecimenCard.tsx";
import "./Book.css";

interface BookshelfProps {
  cards: LibraryCard[];
  onOpen: (card: LibraryCard) => void;
  newId?: string;
  /** Changes whenever the filters change, so books re-shelve with a transition. */
  filterKey: string;
}

const SPINE_TONES = ["walnut", "mahogany", "royal", "aqua", "brass", "umber"] as const;

function hash(id: string): number {
  let h = 0;
  for (const ch of id) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return h;
}

/** The shelf tone a card's spine wears. The pulled cover reuses it so both match. */
function spineTone(card: LibraryCard): string {
  const h = hash(card.id);
  return card.mode === "verify" ? (h % 2 ? "aqua" : "teal") : SPINE_TONES[h % SPINE_TONES.length];
}

export function Bookshelf({ cards, onOpen, newId, filterKey }: BookshelfProps) {
  const [pulledId, setPulledId] = useState<string | null>(null);
  const pulled = cards.find((c) => c.id === pulledId) ?? null;

  if (cards.length === 0) {
    return (
      <div className="card-grid-empty" role="status">
        <p>The drawers are empty. File your first specimen.</p>
      </div>
    );
  }

  return (
    <div className="bookcase">
      <div className="shelf" key={filterKey} role="list" aria-label="Bookshelf">
        {cards.map((card, i) => {
          const h = hash(card.id);
          const tone = spineTone(card);
          const style = {
            "--i": Math.min(i, 18),
            "--h": `${200 + (h % 5) * 9}px`,
            "--w": `${50 + (h % 3) * 7}px`,
            "--tilt": i === cards.length - 1 && cards.length > 3 ? "-4deg" : "0deg",
          } as CSSProperties;
          const isPulled = card.id === pulledId;
          return (
            <div className="shelf-slot" role="listitem" key={card.id} style={style}>
              <button
                type="button"
                className={`book-spine spine-${tone}${isPulled ? " book-spine-pulled" : ""}${card.id === newId ? " book-spine-new" : ""}`}
                aria-pressed={isPulled}
                aria-label={`${card.title}${isPulled ? " (open book)" : ""}`}
                onClick={() => (isPulled ? onOpen(card) : setPulledId(card.id))}
              >
                <span className="spine-band" aria-hidden="true" />
                <span className="spine-title">{card.title}</span>
                <span className="spine-call">{card.call_number.replace("KAT-", "")}</span>
                <span className="spine-mode" aria-hidden="true">{card.mode === "verify" ? "✦" : "❦"}</span>
              </button>
            </div>
          );
        })}
      </div>

      <aside className="cover-stand" aria-live="polite">
        {pulled ? (
          <div className={`book-cover spine-${spineTone(pulled)}`} key={pulled.id}>
            <div className="book-cover-spine" aria-hidden="true" />
            <SpecimenCard card={pulled} onOpen={onOpen} isNew={false} showAudio={false} />
            <p className="cover-hint">Click the cover to open the book</p>
          </div>
        ) : (
          <div className="cover-empty">
            <span className="cover-empty-mark" aria-hidden="true">❦</span>
            <p>Pull a volume from the shelf to see its cover.</p>
          </div>
        )}
      </aside>
    </div>
  );
}

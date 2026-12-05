import type { LibraryCard } from "../../api/types.ts";
import { SpecimenCard } from "../cards/SpecimenCard.tsx";
import "./Library.css";

interface CardGridProps {
  cards: LibraryCard[];
  onOpen: (card: LibraryCard) => void;
  newId?: string;
}

export function CardGrid({ cards, onOpen, newId }: CardGridProps) {
  if (cards.length === 0) {
    return (
      <div className="card-grid-empty" role="status">
        <p>The drawers are empty. File your first specimen.</p>
      </div>
    );
  }

  return (
    <div className="card-grid">
      {cards.map((card) => (
        <SpecimenCard key={card.id} card={card} onOpen={onOpen} isNew={card.id === newId} />
      ))}
    </div>
  );
}

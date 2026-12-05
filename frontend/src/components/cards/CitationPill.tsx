interface CitationPillProps {
  id: number;
  onClick?: (id: number) => void;
}

export function CitationPill({ id, onClick }: CitationPillProps) {
  if (!onClick) {
    return <sup className="citation-pill">[{id}]</sup>;
  }
  return (
    <sup>
      <button
        type="button"
        className="citation-pill citation-pill-action"
        aria-label={`Source ${id}`}
        onClick={(event) => {
          event.stopPropagation();
          onClick(id);
        }}
      >
        [{id}]
      </button>
    </sup>
  );
}

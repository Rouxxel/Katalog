import { useEffect, useRef, useState } from "react";
import type { LibraryFilters, SourceType } from "../../api/types.ts";
import "./Library.css";

interface FilterBarProps {
  filters: LibraryFilters;
  onChange: (filters: LibraryFilters) => void;
}

const SEARCH_DEBOUNCE_MS = 300;

const CHIPS: { value: SourceType | "all"; label: string }[] = [
  { value: "all", label: "All" },
  { value: "url", label: "Web" },
  { value: "pdf", label: "PDF" },
  { value: "docx", label: "DOCX" },
  { value: "youtube", label: "YouTube" },
  { value: "image", label: "IMAGE" },
  { value: "text", label: "Text" },
  { value: "voice", label: "Voice" },
];

export function FilterBar({ filters, onChange }: FilterBarProps) {
  const [query, setQuery] = useState(filters.q);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const latest = useRef({ filters, onChange });

  useEffect(() => {
    latest.current = { filters, onChange };
  });

  useEffect(() => () => clearTimeout(timer.current), []);

  const handleSearch = (value: string) => {
    setQuery(value);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      latest.current.onChange({ ...latest.current.filters, q: value });
    }, SEARCH_DEBOUNCE_MS);
  };

  return (
    <div className="filter-bar">
      <div className="filter-tabs" role="group" aria-label="Filter by source">
        {CHIPS.map((chip) => (
          <button
            key={chip.value}
            type="button"
            className="filter-tab"
            aria-pressed={filters.source === chip.value}
            onClick={() => onChange({ ...filters, source: chip.value })}
          >
            {chip.label}
          </button>
        ))}
      </div>
      <input
        type="search"
        className="filter-search"
        placeholder="Search the catalog"
        aria-label="Search the catalog"
        value={query}
        onChange={(event) => handleSearch(event.target.value)}
      />
    </div>
  );
}

// UI-only: a second control for the existing mode filter (same state as the header tabs).
import type { CardMode } from "../../api/types.ts";
import "./Book.css";

type Mode = CardMode | "all";
const OPTIONS: { mode: Mode; label: string }[] = [
  { mode: "all", label: "All volumes" },
  { mode: "explain", label: "Explanations" },
  { mode: "verify", label: "Verifications" },
];

export function KindFilter({ mode, onChange }: { mode: Mode; onChange: (mode: Mode) => void }) {
  const index = OPTIONS.findIndex((o) => o.mode === mode);
  return (
    <div className="kind-filter-row">
      <div className="kind-filter" role="group" aria-label="Filter by kind" data-mode={mode} style={{ ["--idx" as string]: index }}>
        <span className="kind-filter-thumb" aria-hidden="true" style={{ left: `calc(4px + ${index} * (33.333% - 2.67px))`, width: "calc(33.333% - 5.33px)" }} />
        {OPTIONS.map((o) => (
          <button key={o.mode} type="button" aria-pressed={mode === o.mode} onClick={() => onChange(o.mode)} style={{ flex: 1 }}>
            {o.label}
          </button>
        ))}
      </div>
    </div>
  );
}

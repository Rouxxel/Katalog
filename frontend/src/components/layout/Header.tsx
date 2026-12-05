import type { CardMode } from "../../api/types.ts";
import "./Header.css";

type HeaderMode = CardMode | "all";

interface HeaderProps {
  count: number;
  activeMode: HeaderMode;
  onModeChange: (mode: HeaderMode) => void;
}

const TABS: { mode: HeaderMode; label: string }[] = [
  { mode: "all", label: "All" },
  { mode: "explain", label: "Explanations" },
  { mode: "verify", label: "Fact-Checks" },
];

export function Header({ count, activeMode, onModeChange }: HeaderProps) {
  const noun = count === 1 ? "SPECIMEN" : "SPECIMENS";
  return (
    <header className="katalog-header">
      <div className="katalog-header-inner">
        <div className="katalog-brand">
          <img className="katalog-logo" src="/images/katalog_logo.png" alt="" width={44} height={44} />
          <div>
            <h1 className="katalog-wordmark">KATALOG</h1>
            <p className="katalog-motto">Archivum // Veritas</p>
          </div>
        </div>
        <p className="katalog-counter">{`${count} ${noun} INDEXED`}</p>
        <nav className="katalog-tabs" aria-label="Filter specimens">
          {TABS.map((tab) => (
            <button
              key={tab.mode}
              type="button"
              className="katalog-tab"
              aria-pressed={activeMode === tab.mode}
              onClick={() => onModeChange(tab.mode)}
            >
              {tab.label}
            </button>
          ))}
        </nav>
      </div>
    </header>
  );
}

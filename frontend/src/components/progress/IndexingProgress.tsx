import type { CardMode, StepEvent } from "../../api/types.ts";
import { computeSteps } from "../../lib/steps.ts";
import "./IndexingProgress.css";

interface IndexingProgressProps {
  mode: CardMode;
  steps: StepEvent[];
  error: string | null;
}

function Compass({ paused }: { paused: boolean }) {
  const ticks = Array.from({ length: 12 }, (_, i) => i * 30);
  return (
    <svg
      className={`indexing-compass ${paused ? "compass-paused" : "compass-spin"}`}
      viewBox="0 0 64 64"
      width="64"
      height="64"
      aria-hidden="true"
      focusable="false"
    >
      <circle cx="32" cy="32" r="29" fill="none" stroke="currentColor" strokeWidth="2" />
      <circle cx="32" cy="32" r="24" fill="none" stroke="currentColor" strokeWidth="1" />
      {ticks.map((deg) => (
        <line
          key={deg}
          x1="32"
          y1="4"
          x2="32"
          y2={deg % 90 === 0 ? "11" : "8"}
          stroke="currentColor"
          strokeWidth="1.5"
          transform={`rotate(${deg} 32 32)`}
        />
      ))}
      <polygon points="32,10 36,32 32,54 28,32" fill="currentColor" opacity="0.85" />
      <polygon points="10,32 32,28 54,32 32,36" fill="currentColor" opacity="0.4" />
      <circle cx="32" cy="32" r="3" fill="var(--bg-paper-raised)" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

export function IndexingProgress({ mode, steps, error }: IndexingProgressProps) {
  const rows = computeSteps(mode, steps);
  const failed = error !== null;
  const current = rows.find((row) => row.state === "current");

  return (
    <section
      className={`indexing-progress brass-frame${failed ? " indexing-failed" : ""}`}
      aria-label="Indexing progress"
    >
      <div className="indexing-inner">
        <Compass paused={failed} />
        <div className="indexing-body">
          <h2 className="indexing-title">{failed ? "Indexing interrupted" : "Indexing the specimen"}</h2>
          <ol className="indexing-steps">
            {rows.map((row) => {
              const num = String(row.index + 1).padStart(2, "0");
              const state = failed && row.state === "current" ? "failed" : row.state;
              return (
                <li
                  key={row.index}
                  className={`indexing-step indexing-step-${state}`}
                  aria-current={row.state === "current" ? "step" : undefined}
                >
                  <span className="indexing-mark" aria-hidden="true">
                    {state === "done" ? "\u2713" : state === "failed" ? "\u00d7" : ""}
                  </span>
                  <span className="indexing-num">{num}.</span>
                  <span className="indexing-label">
                    {row.label}
                    {row.state === "pending" || failed ? "" : "\u2026"}
                  </span>
                  <span className="indexing-sr">
                    {state === "done" ? " (done)" : state === "pending" ? " (pending)" : ""}
                  </span>
                </li>
              );
            })}
          </ol>
          <p className="indexing-live" aria-live="polite" role="status">
            {failed || !current ? "" : `Step ${current.index + 1} of ${rows.length}: ${current.label}`}
          </p>
          {failed ? (
            <div className="indexing-error" role="alert">
              <p className="indexing-error-text">{error}</p>
              <p className="indexing-error-hint">Check the source and try again.</p>
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}

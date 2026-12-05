import type { KeyboardEvent, MouseEvent } from "react";
import { useNarration } from "../../hooks/useNarration.ts";
import "./AudioPill.css";

interface AudioPillProps {
  card: { id: string; audio_url?: string };
}

export function AudioPill({ card }: AudioPillProps) {
  const { status, error, toggle } = useNarration(card);
  const playing = status === "playing";
  const loading = status === "loading";

  const label = loading
    ? "Preparing narration"
    : playing
      ? "Pause Archivist narration"
      : "Listen to Archivist";

  const handleClick = (event: MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    void toggle();
  };

  const stopKey = (event: KeyboardEvent<HTMLButtonElement>) => {
    event.stopPropagation();
  };

  return (
    <span className="audio-pill-wrap">
      <button
        type="button"
        className={`audio-pill${playing ? " audio-pill-playing" : ""}${error ? " audio-pill-error" : ""}`}
        aria-label={label}
        aria-pressed={playing}
        aria-busy={loading}
        title={error ?? label}
        onClick={handleClick}
        onKeyDown={stopKey}
        onKeyUp={stopKey}
      >
        {playing ? (
          <span className="audio-pill-bars" data-testid="waveform" aria-hidden="true">
            <span className="waveform-bar" />
            <span className="waveform-bar" />
            <span className="waveform-bar" />
            <span className="waveform-bar" />
          </span>
        ) : (
          <span
            className={`audio-pill-icon${loading ? " compass-spin" : ""}`}
            aria-hidden="true"
          >
            {loading ? "◌" : "▶"}
          </span>
        )}
        <span className="audio-pill-text">{loading ? "Preparing…" : "Listen to Archivist"}</span>
      </button>
      <span className="audio-pill-status" role="status" aria-live="polite">
        {error}
      </span>
    </span>
  );
}

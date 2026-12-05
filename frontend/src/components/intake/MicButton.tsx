import { useRecorder } from "../../hooks/useRecorder.ts";
import "./MicButton.css";

interface MicButtonProps {
  onTranscript: (transcript: string) => void;
  disabled?: boolean;
}

/** Click to start and stop dictation. Renders nothing when the browser cannot record. */
export function MicButton({ onTranscript, disabled = false }: MicButtonProps) {
  const { supported, state, error, toggle } = useRecorder({ onTranscript });
  if (!supported) return null;

  const recording = state === "recording";
  const transcribing = state === "transcribing";
  const label = recording ? "Stop recording" : "Dictate with microphone";

  return (
    <div className="mic">
      <button
        type="button"
        className={`mic-btn${recording ? " mic-recording" : ""}`}
        aria-label={label}
        aria-pressed={recording}
        disabled={disabled || transcribing}
        onClick={toggle}
      >
        {recording && <span className="mic-ripple" aria-hidden="true" />}
        <svg className="mic-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
          {recording ? (
            <rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor" />
          ) : (
            <g fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <rect x="9" y="3" width="6" height="11" rx="3" />
              <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M9 21h6" />
            </g>
          )}
        </svg>
      </button>
      <p className="mic-status" role={error ? "alert" : "status"}>
        {error ?? (transcribing ? "Transcribing..." : recording ? "Recording... click to stop" : "")}
      </p>
    </div>
  );
}

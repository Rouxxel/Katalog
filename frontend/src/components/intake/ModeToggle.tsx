import type { CardMode } from "../../api/types.ts";
import "./Intake.css";

interface ModeToggleProps {
  disabled?: boolean;
  mode: CardMode;
  onChange: (mode: CardMode) => void;
}

const OPTIONS: { mode: CardMode; label: string; hint: string }[] = [
  { mode: "explain", label: "Explain", hint: "Teach me this" },
  { mode: "verify", label: "Verify", hint: "Fact-check this" },
];

export function ModeToggle({ mode, onChange, disabled }: ModeToggleProps) {
  return (
    <div className="mode-toggle" role="group" aria-label="Mode">
      {OPTIONS.map((option) => (
        <button
          key={option.mode}
          type="button"
          disabled={disabled}
          className={`mode-toggle-btn mode-toggle-${option.mode}`}
          aria-pressed={mode === option.mode}
          onClick={() => onChange(option.mode)}
        >
          <span className="mode-toggle-label">{option.label}</span>
          <span className="mode-toggle-hint">{option.hint}</span>
        </button>
      ))}
    </div>
  );
}

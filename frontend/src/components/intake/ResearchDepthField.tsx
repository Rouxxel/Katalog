import { useId } from "react";
import type { ResearchDepth } from "../../api/types";
import "./Intake.css";

interface Props {
  value: ResearchDepth;
  onChange: (value: ResearchDepth) => void;
  disabled: boolean;
}

export function ResearchDepthField({ value, onChange, disabled }: Props) {
  const id = useId();
  return (
    <div className="intake-research-depth">
      <label className="intake-label" htmlFor={id}>Research depth</label>
      <select
        id={id}
        className="intake-input"
        value={value}
        disabled={disabled}
        aria-describedby={`${id}-help`}
        onChange={(event) => onChange(event.target.value === "scholarly" ? "scholarly" : "standard")}
      >
        <option value="standard">Standard</option>
        <option value="scholarly">Scholarly</option>
      </select>
      <p id={`${id}-help`} className="intake-depth-help">
        Standard uses the usual search. Scholarly looks for academic works and may take longer.
      </p>
    </div>
  );
}

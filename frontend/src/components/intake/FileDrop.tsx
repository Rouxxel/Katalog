import { useId, useState } from "react";
import type { DragEvent } from "react";
import "./Intake.css";

interface FileDropProps {
  file: File | null;
  onFile: (file: File | null) => void;
  disabled?: boolean;
  /** Value for the input's accept attribute. */
  accept?: string;
  /** What the drop zone holds, e.g. "document" or "image". */
  noun?: string;
  /** Hint line under the prompt. */
  hint?: string;
}

function formatSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function FileDrop({
  file,
  onFile,
  disabled = false,
  accept = ".pdf,.docx",
  noun = "document",
  hint = ".pdf or .docx, up to 10 MB",
}: FileDropProps) {
  const inputId = useId();
  const [dragging, setDragging] = useState(false);

  const handleDrop = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    setDragging(false);
    if (disabled) return;
    const dropped = event.dataTransfer.files[0];
    if (dropped) onFile(dropped);
  };

  const handleDragOver = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    if (!disabled) setDragging(true);
  };

  const classes = ["file-drop"];
  if (dragging) classes.push("file-drop-active");
  if (disabled) classes.push("file-drop-disabled");

  return (
    <div>
      <label
        htmlFor={inputId}
        className={classes.join(" ")}
        onDragOver={handleDragOver}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
      >
        <input
          id={inputId}
          type="file"
          className="file-drop-input"
          accept={accept}
          disabled={disabled}
          onChange={(event) => {
            onFile(event.target.files?.[0] ?? null);
            event.target.value = "";
          }}
        />
        {file ? (
          <span className="file-drop-name">
            {file.name} <span className="file-drop-size">{formatSize(file.size)}</span>
          </span>
        ) : (
          <span>Drop {noun === "image" ? "an" : "a"} {noun} here, or click to browse</span>
        )}
        <span className="file-drop-note">{hint}</span>
      </label>
      {file && (
        <button type="button" className="intake-link-btn" disabled={disabled} onClick={() => onFile(null)}>
          Remove {noun}
        </button>
      )}
    </div>
  );
}

import { useId, useState } from "react";
import type { FormEvent, KeyboardEvent, ReactNode } from "react";
import type { CardMode, IntakeRequest, ResearchDepth } from "../../api/types.ts";
import {
  MAX_TEXT_CHARS,
  buildIntakeRequest,
  isIntakeEmpty,
  validateFile,
  validateImage,
} from "../../lib/intake.ts";
import type { IntakeTab } from "../../lib/intake.ts";
import { isRecordingSupported } from "../../hooks/useRecorder.ts";
import { FileDrop } from "./FileDrop.tsx";
import { MicButton } from "./MicButton.tsx";
import { PrivacyHint } from "./PrivacyHint";
import { ResearchDepthField } from "./ResearchDepthField";
import { ModeToggle } from "./ModeToggle.tsx";
import "./Intake.css";

interface IntakeDeskProps {
  onSubmit: (req: IntakeRequest) => void;
  busy: boolean;
  initialText?: string;
  initialMode?: CardMode;
  initialDepth?: ResearchDepth;
  /** Optional slot beside the textarea (e.g. a microphone button). */
  micSlot?: ReactNode;
}

const TABS: { id: IntakeTab; label: string }[] = [
  { id: "text", label: "Text" },
  { id: "web", label: "Web article" },
  { id: "youtube", label: "YouTube" },
  { id: "document", label: "Document" },
  { id: "image", label: "Image" },
];

const MAX_NOTE_CHARS = 1000;

const URL_COPY = {
  web: { label: "Article link", placeholder: "https://example.org/article" },
  youtube: { label: "YouTube link", placeholder: "https://www.youtube.com/watch?v=..." },
} as const;

export function IntakeDesk({ onSubmit, busy, micSlot, initialText = "", initialMode = "explain", initialDepth = "standard" }: IntakeDeskProps) {
  const baseId = useId();
  const [mode, setMode] = useState<CardMode>(initialMode);
  const [depth, setDepth] = useState<ResearchDepth>(initialDepth);
  const [tab, setTab] = useState<IntakeTab>("text");
  const [text, setText] = useState(initialText);
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [transcript, setTranscript] = useState<string | null>(null);
  const [note, setNote] = useState("");

  const input = { text, url, file: tab === "image" ? imageFile : file, voice: transcript !== null && text === transcript };
  const empty = isIntakeEmpty(tab, input);
  const submitLabel = mode === "explain" ? "Explain" : "Verify";
  const errorId = `${baseId}-error`;

  const selectTab = (next: IntakeTab) => {
    setTab(next);
    setError(null);
  };

  const handleTranscript = (spoken: string) => {
    setText(spoken.slice(0, MAX_TEXT_CHARS));
    setTranscript(spoken.slice(0, MAX_TEXT_CHARS));
    selectTab("text");
  };

  const mic =
    micSlot ?? (isRecordingSupported() ? <MicButton onTranscript={handleTranscript} disabled={busy} /> : null);

  const handleNoteTranscript = (spoken: string) => {
    setNote((current) => (current.trim() ? `${current.trim()} ${spoken}` : spoken).slice(0, MAX_NOTE_CHARS));
  };

  const noteMic = isRecordingSupported() ? <MicButton onTranscript={handleNoteTranscript} disabled={busy} /> : null;

  const handleTabKey = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    let next = index;
    if (event.key === "ArrowRight") next = (index + 1) % TABS.length;
    else if (event.key === "ArrowLeft") next = (index - 1 + TABS.length) % TABS.length;
    else return;
    event.preventDefault();
    selectTab(TABS[next].id);
    document.getElementById(`${baseId}-tab-${TABS[next].id}`)?.focus();
  };

  const makeFileHandler = (setter: (file: File | null) => void, validate: typeof validateFile) => (next: File | null) => {
    if (next === null) {
      setter(null);
      setError(null);
      return;
    }
    const result = validate(next);
    if (result.ok) {
      setter(next);
      setError(null);
    } else {
      setter(null);
      setError(result.message);
    }
  };
  const handleFile = makeFileHandler(setFile, validateFile);
  const handleImage = makeFileHandler(setImageFile, validateImage);

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (busy || empty) return;
    const result = buildIntakeRequest(tab, mode, input);
    if (!result.ok) {
      setError(result.message);
      return;
    }
    setError(null);
    const trimmedNote = note.trim();
    // The Text tab never carries a note; the other tabs send it only when it has content.
    onSubmit({
      ...result.value,
      ...(depth === "scholarly" ? { research_depth: depth } : {}),
      ...(tab !== "text" && trimmedNote ? { note: trimmedNote } : {}),
    });
  };

  const urlField = tab === "web" || tab === "youtube" ? URL_COPY[tab] : null;

  return (
    <form className={`intake-desk brass-frame intake-${mode}`} onSubmit={handleSubmit} noValidate>
      <div className="intake-inner">
        <div className="intake-head">
          <h2 className="intake-title">Intake desk</h2>
          <ModeToggle
            disabled={busy}
            mode={mode}
            onChange={(next) => {
              setMode(next);
              setError(null);
            }}
          />
        </div>

        <div className="intake-tabs" role="tablist" aria-label="Source type">
          {TABS.map((item, index) => (
            <button
              key={item.id}
              id={`${baseId}-tab-${item.id}`}
              type="button"
              role="tab"
              className="intake-tab"
              aria-selected={tab === item.id}
              aria-controls={`${baseId}-panel`}
              tabIndex={tab === item.id ? 0 : -1}
              onClick={() => selectTab(item.id)}
              onKeyDown={(event) => handleTabKey(event, index)}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div id={`${baseId}-panel`} role="tabpanel" aria-labelledby={`${baseId}-tab-${tab}`} className="intake-panel">
          {tab === "text" && (
            <div className="intake-text-row">
              <div className="intake-field">
                <label htmlFor={`${baseId}-text`} className="intake-label">
                  Text to catalog
                </label>
                <textarea
                  id={`${baseId}-text`}
                  className="intake-input intake-textarea"
                  rows={6}
                  maxLength={MAX_TEXT_CHARS}
                  value={text}
                  disabled={busy}
                  aria-describedby={error ? errorId : undefined}
                  placeholder="Paste a passage, claim or question..."
                  onChange={(event) => {
                    setText(event.target.value);
                    setError(null);
                  }}
                />
                <p className="intake-counter" aria-live="polite">
                  {text.length} / {MAX_TEXT_CHARS}
                </p>
              </div>
              {mic && <div className="intake-mic-slot">{mic}</div>}
            </div>
          )}

          {urlField && (
            <div className="intake-field">
              <label htmlFor={`${baseId}-url`} className="intake-label">
                {urlField.label}
              </label>
              <input
                id={`${baseId}-url`}
                type="url"
                className="intake-input"
                value={url}
                disabled={busy}
                placeholder={urlField.placeholder}
                aria-describedby={error ? errorId : undefined}
                onChange={(event) => {
                  setUrl(event.target.value);
                  setError(null);
                }}
              />
            </div>
          )}

          {tab === "document" && <FileDrop file={file} onFile={handleFile} disabled={busy} />}

          {tab === "image" && (
            <FileDrop
              file={imageFile}
              onFile={handleImage}
              disabled={busy}
              accept=".png,.jpg,.jpeg,.webp,.gif"
              noun="image"
              hint=".png, .jpg, .webp or .gif, up to 10 MB"
            />
          )}

          {tab !== "text" && (
            <div className="intake-text-row intake-note-row">
              <div className="intake-field">
                <label htmlFor={`${baseId}-note`} className="intake-label">
                  Your question or context (optional)
                </label>
                <textarea
                  id={`${baseId}-note`}
                  className="intake-input intake-textarea intake-note"
                  rows={3}
                  maxLength={MAX_NOTE_CHARS}
                  value={note}
                  disabled={busy}
                  placeholder="e.g. Is the second claim still true today?"
                  onChange={(event) => setNote(event.target.value)}
                />
                <p className="intake-counter" aria-live="polite">
                  {note.length} / {MAX_NOTE_CHARS}
                </p>
              </div>
              {noteMic && <div className="intake-mic-slot">{noteMic}</div>}
            </div>
          )}
        </div>

        {error && (
          <p id={errorId} className="intake-error" role="alert">
            {error}
          </p>
        )}

        <ResearchDepthField value={depth} onChange={setDepth} disabled={busy} />
        <PrivacyHint />
        <div className="intake-actions">
          <button type="submit" className={`intake-submit intake-submit-${mode}`} disabled={busy || empty}>
            {submitLabel}
          </button>
        </div>
      </div>
    </form>
  );
}

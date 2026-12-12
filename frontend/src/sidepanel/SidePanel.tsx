import { useRef, useState } from "react";
import type { CardMode, IntakeRequest, ResearchDepth } from "../api/types";
import { BookViewer } from "../components/book/BookViewer";
import { IntakeDesk } from "../components/intake/IntakeDesk";
import { IndexingProgress } from "../components/progress/IndexingProgress";
import { useJob } from "../hooks/useJob";

export default function SidePanel() {
  const job = useJob();
  const intake = useRef<HTMLElement>(null);
  const [mode, setMode] = useState<CardMode>("explain");
  const [draft, setDraft] = useState({ text: "", mode: "explain" as CardMode, depth: "standard" as ResearchDepth, key: 0 });

  function begin(request: IntakeRequest) {
    setMode(request.mode);
    void job.start(request);
  }

  function newBook(text = "", nextMode: CardMode = mode, depth: ResearchDepth = "standard") {
    job.reset();
    setDraft(current => ({ text, mode: nextMode, depth, key: current.key + 1 }));
    if (text) requestAnimationFrame(() => intake.current?.querySelector("textarea")?.focus());
  }

  return (
    <main className="sidepanel">
      <header className="panel-header">
        <img src="./assets/icon.png" alt="" width="38" height="38" />
        <h1>Katalog</h1>
      </header>
      <section ref={intake} className="panel-content" aria-label="Add a book">
        <IntakeDesk key={draft.key} initialText={draft.text} initialMode={draft.mode} initialDepth={draft.depth}
          onSubmit={begin} busy={job.status === "running"} />
        {(job.status === "running" || job.status === "error") && (
          <div aria-live="polite">
            <IndexingProgress mode={mode} steps={job.steps} error={job.error} />
          </div>
        )}
      </section>
      <BookViewer card={job.card} related={[]} onClose={() => newBook()} onOpenRelated={() => {}}
        reused={job.reused} onNewBook={newBook} />
    </main>
  );
}

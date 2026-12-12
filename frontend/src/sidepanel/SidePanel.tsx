import { useState } from "react";
import type { CardMode, IntakeRequest } from "../api/types";
import { BookViewer } from "../components/book/BookViewer";
import { IntakeDesk } from "../components/intake/IntakeDesk";
import { IndexingProgress } from "../components/progress/IndexingProgress";
import { useJob } from "../hooks/useJob";

export default function SidePanel() {
  const job = useJob();
  const [mode, setMode] = useState<CardMode>("explain");
  const [draft, setDraft] = useState({ text: "", mode: "explain" as CardMode, key: 0 });

  function begin(request: IntakeRequest) {
    setMode(request.mode);
    void job.start(request);
  }

  function newBook(text = "", nextMode: CardMode = mode) {
    job.reset();
    setDraft(current => ({ text, mode: nextMode, key: current.key + 1 }));
  }

  return (
    <main className="sidepanel">
      <header className="panel-header">
        <img src="./assets/icon.png" alt="" width="38" height="38" />
        <h1>Katalog</h1>
      </header>
      <section className="panel-content" aria-label="Add a book">
        <IntakeDesk key={draft.key} initialText={draft.text} initialMode={draft.mode}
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

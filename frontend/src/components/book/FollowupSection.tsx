import "./Followup.css";
import { useId, useRef } from "react";
import type { CardMode, LibraryCard, ResearchDepth } from "../../api/types";
import { useJob } from "../../hooks/useJob";
import { usePagedCards } from "../../hooks/useLibrary";
import { PrivacyHint } from "../intake/PrivacyHint";
import { ResearchDepthField } from "../intake/ResearchDepthField";
import { ModeToggle } from "../intake/ModeToggle";
import { IndexingProgress } from "../progress/IndexingProgress";

interface Props {
  mode: CardMode;
  setMode: (mode: CardMode) => void;
  depth: ResearchDepth;
  setDepth: (depth: ResearchDepth) => void;
  question: string;
  setQuestion: (value: string) => void;
  context: LibraryCard | null;
  select: (child: LibraryCard | null) => void;
  job: ReturnType<typeof useJob>;
  books: ReturnType<typeof usePagedCards>;
  submit: () => void;
  newBook?: () => void;
}

export function FollowupSection({ mode, setMode, depth, setDepth, question, setQuestion, context, select, job, books, submit, newBook }: Props) {
  const field = useRef<HTMLTextAreaElement>(null);
  const id = useId();
  const busy = job.status === "running";
  return <section className="book-followups">
    <h3 className="book-heading">Follow up</h3>
    {context && <p>Reading <strong>{context.title}</strong>. <button type="button"
      disabled={busy} onClick={() => select(null)}>Return to the original book</button></p>}
    <form onSubmit={(e) => { e.preventDefault(); if (question.trim() && !busy) submit(); }}>
      <ModeToggle mode={mode} onChange={setMode} disabled={busy} />
      <label htmlFor={id}>Ask a question about this book</label>
      <textarea ref={field} id={id} rows={3} maxLength={2000} value={question} disabled={busy}
        onChange={(e) => { setQuestion(e.target.value); if (job.decision) job.reset(); }} />
      <ResearchDepthField value={depth} onChange={setDepth} disabled={busy} />
      <PrivacyHint />
      {job.decision ? <div role="status">
        <p>{job.decision === "new_book" ? "This question looks like a new topic. Start a new book or revise your question to keep exploring this one." :
          "How does your question relate to this book? Add a little context or start a new book."}</p>
        {newBook && <button type="button" onClick={newBook}>Start a new book</button>}
        <button type="button" onClick={() => { job.reset(); field.current?.focus(); }}>Revise question</button>
      </div> : <button className="intake-submit" type="submit" disabled={busy || !question.trim()}>Ask follow-up</button>}
    </form>
    {(busy || job.error) && <IndexingProgress mode={mode} steps={job.steps} error={job.error} />}
    {job.status === "done" && <p role="status">{job.reused ? "Existing book reused." : "Follow-up published."}</p>}
    {books.error && <p role="alert">{books.error} <button onClick={books.refresh}>Retry</button></p>}
    {books.cards.length > 0 && <ul aria-label="Published follow-ups">
      {books.cards.map((book) => <li key={book.id}><button type="button" disabled={busy}
        onClick={() => select(book)}>{book.title}</button></li>)}
    </ul>}
    {books.more && <button type="button" disabled={books.loading} onClick={books.loadMore}>More follow-ups</button>}
  </section>;
}

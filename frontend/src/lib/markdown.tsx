// UI-only: a small, safe markdown subset for card prose. Builds React elements only
// (no innerHTML, no raw HTML pass-through), so markup in the text is shown as plain text.
import { Fragment } from "react";
import type { ReactNode } from "react";
import { parseBlocks } from "./markdownBlocks.ts";

const INLINE_SRC = /`([^`\n]+)`|\*\*(\S(?:[\s\S]*?\S)?)\*\*|\*([^\s*](?:[^*\n]*?[^\s*])?)\*|_([^\s_](?:[^_\n]*?[^\s_])?)_(?!\w)/;

/** Inline markup: **bold**, *italic*, _italic_, `code`. Leaf text goes through `renderText`. */
function renderInline(text: string, renderText: (s: string) => ReactNode = (s) => s): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  const pushText = (s: string) => {
    if (!s) return;
    const lines = s.split("\n");
    lines.forEach((part, i) => {
      if (i > 0) out.push(<br key={`br${out.length}`} />);
      if (part) out.push(<Fragment key={`t${out.length}`}>{renderText(part)}</Fragment>);
    });
  };
  // A fresh regex per call: nested calls (bold inside list items) must not share lastIndex.
  const INLINE = new RegExp(INLINE_SRC.source, "g");
  let m: RegExpExecArray | null;
  while ((m = INLINE.exec(text)) !== null) {
    // An underscore inside a word (snake_case_name) is not emphasis.
    if (m[4] !== undefined && m.index > 0 && /\w/.test(text.charAt(m.index - 1))) {
      INLINE.lastIndex = m.index + 1;
      continue;
    }
    pushText(text.slice(last, m.index));
    const key = `m${out.length}`;
    if (m[1] !== undefined) out.push(<code key={key}>{m[1]}</code>);
    else if (m[2] !== undefined) out.push(<strong key={key}>{renderInline(m[2], renderText)}</strong>);
    else out.push(<em key={key}>{renderInline((m[3] ?? m[4]) as string, renderText)}</em>);
    last = m.index + m[0].length;
  }
  pushText(text.slice(last));
  return out;
}

interface MarkdownProps {
  text: string;
  /** Renders plain leaf text, e.g. to turn [1] markers into citation pills. */
  renderText?: (s: string) => ReactNode;
}

export function Markdown({ text, renderText }: MarkdownProps) {
  const blocks = parseBlocks(text);
  return (
    <>
      {blocks.map((b, i) => {
        switch (b.type) {
          case "p":
            return <p key={i}>{renderInline(b.text, renderText)}</p>;
          case "h":
            return <p key={i} className="md-subhead">{renderInline(b.text, renderText)}</p>;
          case "ol":
            return (
              <ol key={i} start={b.start}>
                {b.items.map((item, j) => <li key={j}>{renderInline(item, renderText)}</li>)}
              </ol>
            );
          case "ul":
            return (
              <ul key={i}>
                {b.items.map((item, j) => <li key={j}>{renderInline(item, renderText)}</li>)}
              </ul>
            );
        }
      })}
    </>
  );
}

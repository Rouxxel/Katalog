export type TextSegment =
  | { type: "text"; text: string }
  | { type: "citation"; id: number };

const CITATION = /\[(\d+)\]/g;

/** Splits prose into plain text and numeric citation markers like [1]. Non-numeric brackets stay text. */
export function splitCitations(text: string): TextSegment[] {
  const segments: TextSegment[] = [];
  let last = 0;
  for (const match of text.matchAll(CITATION)) {
    const start = match.index;
    if (start > last) {
      segments.push({ type: "text", text: text.slice(last, start) });
    }
    segments.push({ type: "citation", id: Number(match[1]) });
    last = start + match[0].length;
  }
  if (last < text.length) {
    segments.push({ type: "text", text: text.slice(last) });
  }
  return segments;
}

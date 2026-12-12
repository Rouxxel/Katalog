// UI-only: splits a LibraryCard into book pages. Reads card fields, never calls the API.
import { collectBookCitations } from "../../lib/bookCitations";
import { parseBlocks } from "../../lib/markdownBlocks.ts";
import type { FactClaimResult, LibraryCard, SourceCitation, VerdictStatus } from "../../api/types.ts";

export type BookPage =
  | { kind: "toc"; key: string; heading: string }
  | { kind: "followup"; key: string; heading: string }
  | { kind: "title"; card: LibraryCard; key: string; heading: string; verdict?: VerdictStatus; note?: string }
  | { kind: "prose"; key: string; heading: string; text: string; accent?: boolean; cont: boolean }
  | { kind: "claims"; key: string; heading: string; claims: { claim: FactClaimResult; n: number }[]; cont: boolean }
  | { kind: "sources"; key: string; heading: string; sources: SourceCitation[]; cont: boolean }
  | { kind: "related"; key: string; heading: string };

const MAX_PROSE = 760;
const CLAIMS_PER_PAGE = 2;
const SOURCES_PER_PAGE = 3;

/** Splits one run of prose at sentence ends. A "3." inside a number or a citation marker is not an end. */
function sentences(text: string): string[] {
  return text.match(/[\s\S]+?[.!?]+(?:\s*\[\d+\])*(?=\s|$)\s*|[\s\S]+$/g) ?? [text];
}

interface Unit {
  text: string;
  /** What joins this unit to the previous one inside a chunk. */
  sep: string;
}

/** Breaks markdown text into units that may start a page: paragraphs, list items, then sentences. */
function toUnits(text: string, max: number): Unit[] {
  const units: Unit[] = [];
  const add = (body: string, prefix: string, sep: string) => {
    const indented = body.replace(/\n/g, "\n   ");
    if ((prefix + indented).length <= max) {
      units.push({ text: prefix + indented, sep });
      return;
    }
    sentences(body).forEach((s, i) => {
      const piece = s.trim();
      if (piece) units.push({ text: i === 0 ? prefix + piece : piece, sep: i === 0 ? sep : " " });
    });
  };
  parseBlocks(text).forEach((block) => {
    if (block.type === "p") add(block.text, "", "\n\n");
    else if (block.type === "h") units.push({ text: `### ${block.text}`, sep: "\n\n" });
    else {
      block.items.forEach((item, i) =>
        add(item, block.type === "ol" ? `${block.start + i}. ` : "- ", i === 0 ? "\n\n" : "\n"),
      );
    }
  });
  return units;
}

/**
 * Splits long prose onto pages at paragraph, list-item and sentence boundaries, in that order.
 * Markdown stays intact: a list item is never cut at its marker, and a list that continues on
 * the next page keeps its numbering (the page starts at "3. ...").
 */
export function splitProse(text: string, max = MAX_PROSE): string[] {
  if (text.length <= max) return [text];
  const chunks: string[] = [];
  let current = "";
  for (const unit of toUnits(text, max)) {
    if (current && current.length + unit.sep.length + unit.text.length > max) {
      chunks.push(current);
      current = unit.text;
    } else {
      current += (current ? unit.sep : "") + unit.text;
    }
  }
  if (current) chunks.push(current);
  return chunks;
}
function chunk<T>(items: T[], size: number): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < items.length; i += size) out.push(items.slice(i, i + size));
  return out;
}

function contentPages(card: LibraryCard): BookPage[] {
  const pages: BookPage[] = [];
  const prose = (key: string, heading: string, text: string, accent = false) =>
    splitProse(text).forEach((part, i) =>
      pages.push({ kind: "prose", key: `${key}-${i}`, heading, text: part, accent, cont: i > 0 }),
    );

  const report = card.mode === "verify" ? card.verification_report : undefined;
  const note = report?.confidence_note;
  const noteFits = note !== undefined && note.length + card.summary.length < 900;
  pages.push({
    kind: "title",
    card,
    key: "title",
    heading: card.title,
    ...(report ? { verdict: report.overall_verdict } : {}),
    ...(noteFits && note ? { note } : {}),
  });
  if (note && !noteFits) prose("confidence", "Confidence Note", note);

  if (card.mode === "explain" && card.explanation_sections) {
    const s = card.explanation_sections;
    prose("mental", "Mental Model", s.mental_model);
    prose("deep", "Deep Dive", s.deep_dive);
    prose("miss", "What Most People Miss", s.nuances_and_misconceptions);
    prose("curiosity", "Curiosity Thread", s.curiosity_prompt, true);
  }
  if (report) {
    const numbered = report.claims.map((claim, i) => ({ claim, n: i + 1 }));
    chunk(numbered, CLAIMS_PER_PAGE).forEach((claims, i) =>
      pages.push({ kind: "claims", key: `claims-${i}`, heading: "Claim Audit", claims, cont: i > 0 }),
    );
    prose("missing", "Missing Context", report.missing_context);
  }
  return pages;
}

export function buildPages(card: LibraryCard, hasRelated: boolean, child?: LibraryCard | null): BookPage[] {
  const { book, answer, sources } = collectBookCitations(card, child);
  const pages: BookPage[] = [{ kind: "toc", key: "toc", heading: "Contents" }, ...contentPages(book)];
  if (hasRelated) pages.push({ kind: "related", key: "related", heading: "Related Specimens" });
  if (answer) {
    for (const page of contentPages(answer)) {
      pages.push({ ...page, key: "answer-" + page.key, heading: page.kind === "title" ? answer.title : page.heading });
    }
  }
  pages.push({ kind: "followup", key: "followup", heading: "Follow up" });
  const sourcePages = sources.length ? chunk(sources, SOURCES_PER_PAGE) : [[]];
  sourcePages.forEach((sources, i) =>
    pages.push({ kind: "sources", key: `sources-${i}`, heading: "Sources", sources, cont: i > 0 }),
  );
  return pages;
}

/** Contents entries: first page of each heading, 1-based page numbers. */
export function tableOfContents(pages: BookPage[]): { heading: string; page: number }[] {
  const seen = new Set<string>();
  const out: { heading: string; page: number }[] = [];
  pages.forEach((p, i) => {
    if (p.kind === "toc") return;
    const label = p.key === "title" ? "Title & Essence" : p.heading;
    if (seen.has(label)) return;
    seen.add(label);
    out.push({ heading: label, page: i + 1 });
  });
  return out;
}

/** Index of the page holding source `id`, or -1. */
export function pageOfSource(pages: BookPage[], id: number): number {
  return pages.findIndex((p) => p.kind === "sources" && p.sources.some((s) => s.id === id));
}

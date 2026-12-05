// UI-only: splits a LibraryCard into book pages. Reads card fields, never calls the API.
import type { FactClaimResult, LibraryCard, SourceCitation, VerdictStatus } from "../../api/types.ts";

export type BookPage =
  | { kind: "toc"; key: string; heading: string }
  | { kind: "title"; key: string; heading: string; verdict?: VerdictStatus; note?: string }
  | { kind: "prose"; key: string; heading: string; text: string; accent?: boolean; cont: boolean }
  | { kind: "claims"; key: string; heading: string; claims: { claim: FactClaimResult; n: number }[]; cont: boolean }
  | { kind: "sources"; key: string; heading: string; sources: SourceCitation[]; cont: boolean }
  | { kind: "related"; key: string; heading: string };

const MAX_PROSE = 760;
const CLAIMS_PER_PAGE = 2;
const SOURCES_PER_PAGE = 3;

/** Splits long prose at sentence ends so no page has to squeeze. */
export function splitProse(text: string, max = MAX_PROSE): string[] {
  if (text.length <= max) return [text];
  const sentences = text.match(/[^.!?]+[.!?]+(\s*\[\d+\])*\s*|[^.!?]+$/g) ?? [text];
  const chunks: string[] = [];
  let current = "";
  for (const s of sentences) {
    if (current && current.length + s.length > max) {
      chunks.push(current.trim());
      current = "";
    }
    current += s;
  }
  if (current.trim()) chunks.push(current.trim());
  return chunks;
}

function chunk<T>(items: T[], size: number): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < items.length; i += size) out.push(items.slice(i, i + size));
  return out;
}

export function buildPages(card: LibraryCard, hasRelated: boolean): BookPage[] {
  const pages: BookPage[] = [{ kind: "toc", key: "toc", heading: "Contents" }];
  const prose = (key: string, heading: string, text: string, accent = false) =>
    splitProse(text).forEach((part, i) =>
      pages.push({ kind: "prose", key: `${key}-${i}`, heading, text: part, accent, cont: i > 0 }),
    );

  const report = card.mode === "verify" ? card.verification_report : undefined;
  const note = report?.confidence_note;
  const noteFits = note !== undefined && note.length + card.summary.length < 900;
  pages.push({
    kind: "title",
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
  chunk(card.citations, SOURCES_PER_PAGE).forEach((sources, i) =>
    pages.push({ kind: "sources", key: `sources-${i}`, heading: "Sources", sources, cont: i > 0 }),
  );
  if (hasRelated) pages.push({ kind: "related", key: "related", heading: "Related Specimens" });
  return pages;
}

/** Contents entries: first page of each heading, 1-based page numbers. */
export function tableOfContents(pages: BookPage[]): { heading: string; page: number }[] {
  const seen = new Set<string>();
  const out: { heading: string; page: number }[] = [];
  pages.forEach((p, i) => {
    if (p.kind === "toc") return;
    const label = p.kind === "title" ? "Title & Essence" : p.heading;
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

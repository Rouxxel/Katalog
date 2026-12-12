// UI-only: renders a LibraryCard as a plain-text PDF in the browser. No dependencies, no network.
import type { LibraryCard } from "../api/types.ts";
import { citationMetadata, collectBookCitations } from "./bookCitations";
import { expandInlineLists } from "./markdownBlocks.ts";

interface Line {
  text: string;
  size: number;
  bold: boolean;
  indent: number;
  gap: number;
}

const PAGE_W = 595;
const PAGE_H = 842;
const MARGIN = 56;
const WIN_ANSI: Record<string, number> = {
  "\u2013": 0x96, "\u2014": 0x97, "\u2018": 0x91, "\u2019": 0x92, "\u201C": 0x93, "\u201D": 0x94,
  "\u2022": 0x95, "\u2026": 0x85, "\u2018\u2019": 0x27,
};

/** Drops markdown markers so the PDF reads as plain text. List numbers and bullets stay. */
function plain(text: string): string {
  return expandInlineLists(text.replace(/\r\n?/g, "\n"))
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/(^|[\s(])[*_]([^\s*_][^*_\n]*?)[*_](?=[\s).,;:!?]|$)/g, "$1$2")
    .replace(/`([^`\n]+)`/g, "$1")
    .replace(/^[ \t]*#{1,6}[ \t]+/gm, "")
    .replace(/^[ \t]*[-*][ \t]+/gm, "\u2022 ");
}

/** Characters the built-in PDF font lacks, mapped to close plain equivalents. */
const PLAIN_EQUIVALENTS: [RegExp, string][] = [
  [/[\u2010\u2011\u2012\u2212]/g, "-"],
  [/[\u00A0\u2002-\u200A\u202F\u205F]/g, " "],
  [/\u00AD|\u200B|\u200C|\u200D|\uFEFF/g, ""],
];
const SUBSCRIPTS = "\u2080\u2081\u2082\u2083\u2084\u2085\u2086\u2087\u2088\u2089";

function normalizeChars(text: string): string {
  let out = text;
  for (const [pattern, replacement] of PLAIN_EQUIVALENTS) out = out.replace(pattern, replacement);
  return out.replace(/[\u2080-\u2089]/g, (ch) => String(SUBSCRIPTS.indexOf(ch)));
}

function toWinAnsi(raw: string): string {
  const text = normalizeChars(raw);
  let out = "";
  for (const ch of text) {
    const code = ch.codePointAt(0) ?? 63;
    if (ch === "\n" || (code >= 32 && code < 127)) out += ch;
    else if (WIN_ANSI[ch] !== undefined) out += String.fromCharCode(WIN_ANSI[ch]);
    else if (code >= 160 && code < 256) out += ch;
    else out += "?";
  }
  return out;
}

const escapePdf = (s: string) => s.replace(/[\\()]/g, (c) => `\\${c}`);

function wrap(text: string, size: number, width: number): string[] {
  const perLine = Math.max(10, Math.floor(width / (size * 0.54)));
  const out: string[] = [];
  for (const para of text.split("\n")) {
    let line = "";
    for (const word of para.split(/\s+/).filter(Boolean)) {
      if (line && line.length + 1 + word.length > perLine) {
        out.push(line);
        line = word;
      } else {
        line = line ? `${line} ${word}` : word;
      }
    }
    out.push(line);
  }
  return out;
}

function cardLines(root: LibraryCard, child?: LibraryCard | null): Line[] {
  const lines: Line[] = [];
  const width = PAGE_W - MARGIN * 2;
  const add = (text: string, size = 10.5, bold = false, gap = 6, indent = 0) =>
    wrap(toWinAnsi(plain(text)), size, width - indent).forEach((t, i) =>
      lines.push({ text: t, size, bold, indent, gap: i === 0 ? gap : 0 }),
    );

  const { book, answer, sources } = collectBookCitations(root, child);
  function addCard(card: LibraryCard) {
    add(`${card.call_number}  |  ${card.source_type}  |  ${card.source_label}`, 8.5, false, 0);
    add(card.title, 20, true, 8);
    if (card.research_depth === "scholarly") add("Scholarly research", 8.5, false, 4);
    if (card.tags.length) add(card.tags.join(", "), 8.5, false, 4);
    add(card.summary, 11, false, 12);

    const sections = card.explanation_sections;
    if (card.mode === "explain" && sections) {
      add("Mental Model", 13, true, 16);
      add(sections.mental_model);
      add("Deep Dive", 13, true, 16);
      add(sections.deep_dive);
      add("What Most People Miss", 13, true, 16);
      add(sections.nuances_and_misconceptions);
      add("Curiosity Thread", 13, true, 16);
      add(sections.curiosity_prompt);
    }
    const report = card.mode === "verify" ? card.verification_report : undefined;
    if (report) {
      add(`Overall Verdict: ${report.overall_verdict.replace(/_/g, " ")}`, 13, true, 16);
      add(report.confidence_note);
      add("Claim Audit", 13, true, 16);
      report.claims.forEach((c, i) => {
        add(`${i + 1}. ${c.claim}`, 11, true, 10);
        add(`Verdict: ${c.verdict.replace(/_/g, " ")}`, 9, false, 2, 14);
        add(c.explanation, 10.5, false, 2, 14);
        if (c.citation_ids.length) add(c.citation_ids.map((n) => `[${n}]`).join(" "), 9, false, 1, 14);
      });
      add("Missing Context", 13, true, 16);
      add(report.missing_context);
    }
  }
  addCard(book);
  if (answer) {
    add("Follow up", 16, true, 18);
    addCard(answer);
  }
  if (sources.length) {
    add("Sources", 13, true, 16);
    sources.forEach((s) => {
      add(`[${s.id}] ${s.title}`, 10, true, 6);
      add(s.url, 9, false, 1, 14);
      for (const item of citationMetadata(s)) add(item, 9, false, 1, 14);
    });
  }
  return lines;
}

/** Builds the PDF file bytes (A4, Helvetica) for a card. */
export function buildCardPdf(card: LibraryCard, child?: LibraryCard | null): Uint8Array {
  const pages: Line[][] = [[]];
  let y = PAGE_H - MARGIN;
  for (const line of cardLines(card, child)) {
    const lead = line.size * 1.35;
    if (y - line.gap - lead < MARGIN) {
      pages.push([]);
      y = PAGE_H - MARGIN;
    } else {
      y -= line.gap;
    }
    y -= lead;
    pages[pages.length - 1]?.push({ ...line, gap: y });
  }

  // Objects: 1 catalog, 2 pages, 3 regular font, 4 bold font, then (page, content) pairs.
  const objects: string[] = [];
  const kids = pages.map((_, i) => `${5 + i * 2} 0 R`).join(" ");
  objects[1] = "<< /Type /Catalog /Pages 2 0 R >>";
  objects[2] = `<< /Type /Pages /Kids [${kids}] /Count ${pages.length} >>`;
  objects[3] = "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>";
  objects[4] = "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>";
  pages.forEach((page, i) => {
    const stream = page
      .map((l) => `BT /${l.bold ? "F2" : "F1"} ${l.size} Tf ${MARGIN + l.indent} ${l.gap.toFixed(2)} Td (${escapePdf(l.text)}) Tj ET`)
      .join("\n");
    objects[5 + i * 2] =
      `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${PAGE_W} ${PAGE_H}] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents ${6 + i * 2} 0 R >>`;
    objects[6 + i * 2] = `<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`;
  });

  let out = "%PDF-1.4\n";
  const offsets: number[] = [];
  for (let i = 1; i < objects.length; i++) {
    offsets[i] = out.length;
    out += `${i} 0 obj\n${objects[i]}\nendobj\n`;
  }
  const xref = out.length;
  out += `xref\n0 ${objects.length}\n0000000000 65535 f \n`;
  for (let i = 1; i < objects.length; i++) out += `${String(offsets[i]).padStart(10, "0")} 00000 n \n`;
  out += `trailer\n<< /Size ${objects.length} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;

  const bytes = new Uint8Array(out.length);
  for (let i = 0; i < out.length; i++) bytes[i] = out.charCodeAt(i) & 0xff;
  return bytes;
}

export function pdfFileName(card: LibraryCard): string {
  const slug = card.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 50);
  return `${card.call_number}${slug ? `-${slug}` : ""}.pdf`;
}

/** Builds the PDF and saves it to the device through a temporary download link. */
export function downloadCardPdf(card: LibraryCard, child?: LibraryCard | null): void {
  const blob = new Blob([buildCardPdf(card, child) as BlobPart], { type: "application/pdf" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = pdfFileName(card);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
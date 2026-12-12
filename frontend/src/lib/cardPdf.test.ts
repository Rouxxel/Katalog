// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import type { LibraryCard } from "../api/types.ts";
import { buildCardPdf, downloadCardPdf, pdfFileName } from "./cardPdf.ts";

const card: LibraryCard = {
  id: "1",
  call_number: "KAT-007",
  created_at: "2026-12-05T10:00:00Z",
  mode: "verify",
  source_type: "text",
  source_label: "Pasted text",
  title: "Tides (a \"test\")",
  tags: ["physics"],
  summary: "1. **Light** \u2013 NADPH [1]. 2. *Calvin* \u2013 stroma.",
  citations: [{ id: 1, title: "Src", url: "https://example.org", domain: "example.org", snippet: "s" }],
  verification_report: {
    overall_verdict: "MOSTLY_ACCURATE",
    confidence_note: "Good.",
    claims: [{ claim: "A", verdict: "VERIFIED", explanation: "Because.", citation_ids: [1] }],
    missing_context: "None.",
  },
};

afterEach(() => vi.restoreAllMocks());

const asText = (b: Uint8Array) => Array.from(b, (c) => String.fromCharCode(c)).join("");

describe("cardPdf", () => {
  it("maps non-breaking hyphens, narrow spaces and subscripts to plain text", () => {
    const text = asText(buildCardPdf({ ...card, summary: "fact\u2011checking 12.4\u202FK CO\u2082" }));
    expect(text).toContain("(fact-checking 12.4 K CO2)");
  });
  it("puts each list item and bullet on its own line", () => {
    const text = asText(buildCardPdf({ ...card, summary: "1. **Light** first [1]. 2. **Dark** second.\n\n- one\n- two" }));
    expect(text).toContain("(1. Light first [1].)");
    expect(text).toContain("(2. Dark second.)");
    expect(text).toContain("(\x95 one)");
    expect(text).toContain("(\x95 two)");
    expect(text).not.toContain("?");
  });
  it("builds a well-formed PDF with the card text and escaped parens", () => {
    const text = asText(buildCardPdf(card));
    expect(text.startsWith("%PDF-1.4")).toBe(true);
    expect(text.trimEnd().endsWith("%%EOF")).toBe(true);
    expect(text).toContain("Tides \\(a \"test\"\\)");
    expect(text).toContain("KAT-007");
    expect(text).toContain("Overall Verdict: MOSTLY ACCURATE");
    expect(text).not.toContain("**");
    const xref = Number(/startxref\n(\d+)/.exec(text)?.[1]);
    expect(text.slice(xref, xref + 4)).toBe("xref");
  });

  it("includes provenance in Sources after the selected follow-up", () => {
    const answer: LibraryCard = {
      ...card, id: "2", title: "Follow-up finding", research_depth: "scholarly",
      citations: [{ ...card.citations[0], publication_type: "preprint", publication_year: 2024,
        venue: "Archive", doi: "10.0000/example", evidence_level: "abstract" }],
    };
    const text = asText(buildCardPdf(card, answer));
    expect(text.indexOf("([1] Src)")).toBeGreaterThan(text.indexOf("(Sources)"));
    expect(text.indexOf("(Sources)")).toBeGreaterThan(text.indexOf("(Follow-up finding)"));
    expect(text).toContain("([2] Src)");
    expect(text).toContain("(preprint)");
    expect(text).toContain("(2024)");
    expect(text).toContain("(Archive)");
    expect(text).toContain("(DOI 10.0000/example)");
    expect(text).toContain("(Abstract-only evidence)");
  });

  it("adds pages for long cards", () => {
    const long = { ...card, summary: "word ".repeat(3000) };
    expect(asText(buildCardPdf(long))).toMatch(/\/Count [2-9]/);
  });

  it("names the file from the call number and title", () => {
    expect(pdfFileName(card)).toBe("KAT-007-tides-a-test.pdf");
  });

  it("downloads through a temporary link", () => {
    const create = vi.fn(() => "blob:x");
    URL.createObjectURL = create;
    URL.revokeObjectURL = vi.fn();
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    downloadCardPdf(card);
    expect(create).toHaveBeenCalledTimes(1);
    expect(click).toHaveBeenCalledTimes(1);
  });
});
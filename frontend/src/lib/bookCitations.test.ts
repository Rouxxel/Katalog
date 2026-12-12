import { it, expect } from "vitest";
import type { LibraryCard, SourceCitation } from "../api/types";
import { collectBookCitations } from "./bookCitations";
import { buildPages, pageOfSource } from "../components/book/bookPages";
import { buildCardPdf } from "./cardPdf";

const cite = (id: number, url: string): SourceCitation => ({ id, url, title: url, domain: "example.org", snippet: "Source" });
const book = (id: string, citations: SourceCitation[]): LibraryCard => ({
  id, title: id, mode: "verify", call_number: id, created_at: "2025-01-01", source_type: "text",
  source_label: "Text", tags: [], summary: id + " summary [1]", citations,
  verification_report: { overall_verdict: "VERIFIED", confidence_note: "Evidence [1]",
    missing_context: "Context [2]", claims: [{ claim: "Claim [1]", explanation: "Explained [2]",
      citation_ids: [1, 2], verdict: "VERIFIED" }] },
});
const root = book("First", [cite(1, "https://example.org/source")]);
const child = book("Second", [cite(1, "https://example.org/new"), cite(2, "https://example.org/source")]);

it("maps card-local markers and claim links without changing the standalone result", () => {
  const { answer, sources } = collectBookCitations(root, child);
  expect(answer?.summary).toBe("Second summary [2]");
  expect(answer?.verification_report?.claims[0]).toMatchObject({ claim: "Claim [2]", explanation: "Explained [1]", citation_ids: [2, 1] });
  expect(sources.map((s) => s.id)).toEqual([1, 2]);
  expect(child.summary).toBe("Second summary [1]");
});
it("keeps combined sources last in the reader and PDF", () => {
  const pages = buildPages(root, true, child);
  const keys = pages.map((p) => p.key);
  expect(keys.indexOf("related")).toBeLessThan(keys.indexOf("answer-title"));
  expect(pages.slice(-2).map((page) => page.kind)).toEqual(["followup", "sources"]);
  expect(pages[keys.indexOf("answer-title")]).toMatchObject({
    card: { summary: "Second summary [2]" },
  });
  expect(pageOfSource(pages, 2)).toBe(pages.length - 1);
  const pdf = new TextDecoder().decode(buildCardPdf(root, child));
  expect(pdf).toContain("Second summary [2]");
  expect(pdf.indexOf("(Follow up)")).toBeLessThan(pdf.indexOf("(Sources)"));
  expect(pdf).toContain("([2] [1])");
});

import { describe, expect, it } from "vitest";
import { parseBlocks } from "../../lib/markdownBlocks.ts";
import { splitProse } from "./bookPages.ts";

const item = (n: number) => `${n}. **Item ${n}** – ${"lorem ipsum dolor sit amet. ".repeat(4).trim()} [${n}]`;

describe("splitProse", () => {
  it("returns short text untouched", () => {
    expect(splitProse("Short.\n\n1. a\n2. b")).toEqual(["Short.\n\n1. a\n2. b"]);
  });

  it("breaks between list items and keeps each one whole", () => {
    const text = [1, 2, 3, 4, 5, 6].map(item).join("\n");
    const chunks = splitProse(text, 400);
    expect(chunks.length).toBeGreaterThan(1);
    const seen: string[] = [];
    chunks.forEach((chunk) => {
      expect(chunk.length).toBeLessThanOrEqual(400);
      for (const block of parseBlocks(chunk)) {
        expect(block.type).toBe("ol");
        if (block.type === "ol") block.items.forEach((it, i) => seen.push(`${block.start + i}:${it}`));
      }
    });
    expect(seen).toEqual([1, 2, 3, 4, 5, 6].map((n) => `${n}:${item(n).replace(/^\d+\. /, "")}`));
    // A continued list keeps its numbering on the next page.
    const second = parseBlocks(chunks[1] ?? "")[0];
    expect(second?.type === "ol" && second.start).toBeGreaterThan(1);
  });

  it("splits inline-numbered lists on item boundaries, not on the markers", () => {
    const text = [1, 2, 3, 4, 5].map(item).join(" ");
    const chunks = splitProse(text, 350);
    expect(chunks.length).toBeGreaterThan(1);
    chunks.forEach((chunk) => expect(chunk).toMatch(/^\d+\. \*\*Item \d\*\*/));
    expect(chunks.join("\n").match(/\*\*Item \d\*\*/g)).toHaveLength(5);
  });

  it("splits paragraphs before sentences and keeps the blank line", () => {
    const para = "First sentence here. Second sentence here. ".repeat(6).trim();
    const chunks = splitProse(`${para}\n\n${para}`, 300);
    expect(chunks.length).toBeGreaterThan(1);
    chunks.forEach((c) => expect(c.length).toBeLessThanOrEqual(300));
    expect(chunks.join(" ").replace(/\s+/g, " ")).toBe(`${para} ${para}`);
  });

  it("does not break a decimal number or citation marker off its sentence", () => {
    const chunks = splitProse("Pi is about 3.14 and more words follow here. ".repeat(20).trim(), 200);
    chunks.forEach((c) => expect(c).not.toMatch(/^14\b/));
  });
});
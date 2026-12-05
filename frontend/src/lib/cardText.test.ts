import { describe, expect, it } from "vitest";
import { splitCitations } from "./cardText.ts";

describe("splitCitations", () => {
  it("returns a single text segment when there are no citations", () => {
    expect(splitCitations("plain fact.")).toEqual([{ type: "text", text: "plain fact." }]);
  });

  it("returns no segments for empty text", () => {
    expect(splitCitations("")).toEqual([]);
  });

  it("splits adjacent citations", () => {
    expect(splitCitations("fact [1][2].")).toEqual([
      { type: "text", text: "fact " },
      { type: "citation", id: 1 },
      { type: "citation", id: 2 },
      { type: "text", text: "." },
    ]);
  });

  it("keeps a non-numeric bracket as text", () => {
    expect(splitCitations("see [abc] and [3]")).toEqual([
      { type: "text", text: "see [abc] and " },
      { type: "citation", id: 3 },
    ]);
  });

  it("handles a citation at the very start", () => {
    expect(splitCitations("[12] first")).toEqual([
      { type: "citation", id: 12 },
      { type: "text", text: " first" },
    ]);
  });
});

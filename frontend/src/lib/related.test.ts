import { describe, expect, it, vi } from "vitest";
import type { LibraryCard, LibraryCardDetail } from "../api/types.ts";
import { resolveRelated } from "./related.ts";

const makeCard = (id: string): LibraryCard => ({
  id,
  call_number: `KAT-${id}`,
  created_at: "2026-12-05T10:00:00Z",
  mode: "explain",
  source_type: "text",
  source_label: "Pasted text",
  title: `Card ${id}`,
  tags: [],
  summary: "Summary.",
  citations: [],
});

const detail = (id: string): LibraryCardDetail => ({ card: makeCard(id), related_ids: [] });

describe("resolveRelated", () => {
  it("uses loaded cards without fetching and keeps id order", async () => {
    const fetchCard = vi.fn();
    const out = await resolveRelated(["2", "1"], [makeCard("1"), makeCard("2")], fetchCard);
    expect(out.map((c) => c.id)).toEqual(["2", "1"]);
    expect(fetchCard).not.toHaveBeenCalled();
  });

  it("fetches cards that are not loaded", async () => {
    const fetchCard = vi.fn((id: string) => Promise.resolve(detail(id)));
    const out = await resolveRelated(["1", "9"], [makeCard("1")], fetchCard);
    expect(out.map((c) => c.id)).toEqual(["1", "9"]);
    expect(fetchCard).toHaveBeenCalledTimes(1);
    expect(fetchCard).toHaveBeenCalledWith("9");
  });

  it("skips failed fetches, duplicates and the card itself", async () => {
    const fetchCard = vi.fn((id: string) =>
      id === "bad" ? Promise.reject(new Error("nope")) : Promise.resolve(detail(id)),
    );
    const out = await resolveRelated(["5", "bad", "5", "self"], [], fetchCard, "self");
    expect(out.map((c) => c.id)).toEqual(["5"]);
  });

  it("returns an empty list for no ids", async () => {
    expect(await resolveRelated([], [], vi.fn())).toEqual([]);
  });
});

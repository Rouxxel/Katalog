import { describe, expect, it } from "vitest";
import type { StepEvent } from "../api/types.ts";
import { computeSteps, stepLabel } from "./steps.ts";

const VERIFY_KEYS = [
  "reading_source",
  "extracting_claims",
  "consulting_archives",
  "weighing_evidence",
  "binding_card",
];

function events(upTo: number, keys = VERIFY_KEYS): StepEvent[] {
  return keys.slice(0, upTo + 1).map((key, index) => ({
    index,
    total: keys.length,
    key,
    label: `server ${key}`,
  }));
}

describe("computeSteps", () => {
  it("marks earlier steps done, the latest current and the rest pending", () => {
    const rows = computeSteps("verify", events(2));
    expect(rows.map((r) => r.state)).toEqual(["done", "done", "current", "pending", "pending"]);
    expect(rows.map((r) => r.key)).toEqual(VERIFY_KEYS);
    expect(rows[0].label).toBe("Reading the source");
    expect(rows[2].label).toBe("Consulting the archives");
  });

  it("shows the first step as current before any event arrives", () => {
    const rows = computeSteps("explain", []);
    expect(rows).toHaveLength(4);
    expect(rows.map((r) => r.state)).toEqual(["current", "pending", "pending", "pending"]);
    expect(rows[2].key).toBe("drafting_specimen");
  });

  it("uses the server total when it differs from the default", () => {
    const rows = computeSteps("explain", [
      { index: 0, total: 6, key: "reading_source", label: "x" },
    ]);
    expect(rows).toHaveLength(6);
  });

  it("falls back to the server label for unknown keys", () => {
    const rows = computeSteps("explain", [
      { index: 0, total: 4, key: "reading_source", label: "Reading" },
      { index: 1, total: 4, key: "mystery_step", label: "Doing a mystery" },
    ]);
    expect(rows[1].key).toBe("mystery_step");
    expect(rows[1].label).toBe("Doing a mystery");
    expect(rows[1].state).toBe("current");
  });

  it("marks every step done except the last when the final step starts", () => {
    const rows = computeSteps("verify", events(4));
    expect(rows.map((r) => r.state)).toEqual(["done", "done", "done", "done", "current"]);
  });
});

describe("stepLabel", () => {
  it("returns the archival label for known keys", () => {
    expect(stepLabel("binding_card", "x")).toBe("Binding the specimen card");
  });

  it("returns the fallback for unknown keys", () => {
    expect(stepLabel("nope", "Server says")).toBe("Server says");
  });
});

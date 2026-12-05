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
const EXPLAIN_KEYS = ["reading_source", "consulting_archives", "drafting_specimen", "binding_card"];
const VERIFY_LABELS = [
  "Reading the source",
  "Extracting claims from the source",
  "Consulting the archives",
  "Weighing the evidence",
  "Binding the specimen card",
];
const EXPLAIN_LABELS = [
  "Reading the source",
  "Consulting the archives",
  "Drafting the specimen",
  "Binding the specimen card",
];

/** Real server shape: index is 1-based. `position` is the 1-based step that just started. */
function events(position: number, keys: string[] = VERIFY_KEYS): StepEvent[] {
  return keys.slice(0, position).map((key, i) => ({
    index: i + 1,
    total: keys.length,
    key,
    label: `server ${key}`,
  }));
}

describe("computeSteps with 1-based server events", () => {
  it.each([1, 2, 3, 4, 5])("verify event %i makes that step current exactly once", (position) => {
    const rows = computeSteps("verify", events(position));
    expect(rows).toHaveLength(5);
    expect(rows.map((r) => r.label)).toEqual(VERIFY_LABELS);
    expect(rows.filter((r) => r.state === "current")).toHaveLength(1);
    expect(rows[position - 1].state).toBe("current");
    expect(rows.filter((r) => r.state === "done")).toHaveLength(position - 1);
    expect(rows.slice(0, position - 1).every((r) => r.state === "done")).toBe(true);
    expect(rows.slice(position).every((r) => r.state === "pending")).toBe(true);
  });

  it.each([1, 2, 3, 4])("explain event %i makes that step current exactly once", (position) => {
    const rows = computeSteps("explain", events(position, EXPLAIN_KEYS));
    expect(rows).toHaveLength(4);
    expect(rows.map((r) => r.label)).toEqual(EXPLAIN_LABELS);
    expect(rows.filter((r) => r.state === "current")).toHaveLength(1);
    expect(rows[position - 1].state).toBe("current");
    expect(rows.filter((r) => r.state === "done")).toHaveLength(position - 1);
  });

  it("falls back to the 1-based index for an unknown key", () => {
    const rows = computeSteps("verify", [
      { index: 1, total: 5, key: "reading_source", label: "a" },
      { index: 2, total: 5, key: "mystery_step", label: "Doing a mystery" },
    ]);
    expect(rows.map((r) => r.state)).toEqual(["done", "current", "pending", "pending", "pending"]);
    expect(rows[1].label).toBe("Doing a mystery");
    expect(rows.filter((r) => r.label === "Reading the source")).toHaveLength(1);
  });
});

describe("computeSteps defaults", () => {
  it("shows the first step as current before any event arrives", () => {
    const rows = computeSteps("explain", []);
    expect(rows).toHaveLength(4);
    expect(rows.map((r) => r.state)).toEqual(["current", "pending", "pending", "pending"]);
    expect(rows[2].key).toBe("drafting_specimen");
  });

  it("uses the server total when it differs from the default", () => {
    const rows = computeSteps("explain", [{ index: 1, total: 6, key: "reading_source", label: "x" }]);
    expect(rows).toHaveLength(6);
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

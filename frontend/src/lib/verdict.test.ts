import { describe, expect, it } from "vitest";
import type { VerdictStatus } from "../api/types.ts";
import { verdictColorClass, verdictLabel } from "./verdict.ts";

const CASES: Array<[VerdictStatus, string, string]> = [
  ["VERIFIED", "VERIFIED", "verdict-verified"],
  ["MOSTLY_ACCURATE", "MOSTLY ACCURATE", "verdict-mostly-accurate"],
  ["DISPUTED", "DISPUTED / NUANCED", "verdict-disputed"],
  ["MISLEADING", "MISLEADING / FALSE", "verdict-misleading"],
  ["UNVERIFIED", "UNVERIFIED", "verdict-unverified"],
];

describe("verdict helpers", () => {
  it.each(CASES)("labels %s", (verdict, label) => {
    expect(verdictLabel(verdict)).toBe(label);
  });

  it.each(CASES)("maps %s to its color class", (verdict, _label, cls) => {
    expect(verdictColorClass(verdict)).toBe(cls);
  });

  it("gives every verdict a distinct label and class", () => {
    expect(new Set(CASES.map(([v]) => verdictLabel(v))).size).toBe(5);
    expect(new Set(CASES.map(([v]) => verdictColorClass(v))).size).toBe(5);
  });
});
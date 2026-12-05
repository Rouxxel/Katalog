import type { VerdictStatus } from "../api/types.ts";

const LABELS: Record<VerdictStatus, string> = {
  VERIFIED: "VERIFIED",
  MOSTLY_ACCURATE: "MOSTLY ACCURATE",
  DISPUTED: "DISPUTED / NUANCED",
  MISLEADING: "MISLEADING / FALSE",
  UNVERIFIED: "UNVERIFIED",
};

const COLOR_CLASSES: Record<VerdictStatus, string> = {
  VERIFIED: "verdict-verified",
  MOSTLY_ACCURATE: "verdict-mostly-accurate",
  DISPUTED: "verdict-disputed",
  MISLEADING: "verdict-misleading",
  UNVERIFIED: "verdict-unverified",
};

export function verdictLabel(verdict: VerdictStatus): string {
  return LABELS[verdict];
}

export function verdictColorClass(verdict: VerdictStatus): string {
  return COLOR_CLASSES[verdict];
}
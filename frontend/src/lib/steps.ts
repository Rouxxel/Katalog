import type { CardMode, StepEvent } from "../api/types.ts";

export type StepState = "done" | "current" | "pending";

export interface StepRow {
  index: number;
  key: string;
  label: string;
  state: StepState;
}

export const STEP_KEYS: Record<CardMode, readonly string[]> = {
  explain: ["reading_source", "consulting_archives", "drafting_specimen", "binding_card"],
  verify: [
    "reading_source",
    "extracting_claims",
    "consulting_archives",
    "weighing_evidence",
    "binding_card",
  ],
};

const LABELS: Record<string, string> = {
  reading_source: "Reading the source",
  extracting_claims: "Extracting claims from the source",
  consulting_archives: "Consulting the archives",
  drafting_specimen: "Drafting the specimen",
  weighing_evidence: "Weighing the evidence",
  binding_card: "Binding the specimen card",
};

/** Archival label for a step key, or the fallback when the key is unknown. */
export function stepLabel(key: string, fallback: string): string {
  return LABELS[key] ?? fallback;
}

/**
 * Builds the numbered step list from the step events received so far.
 * The server emits an event when a step starts, so the highest received index
 * is the current step, earlier steps are done and later ones are pending.
 * Before any event arrives the first step is current.
 */
export function computeSteps(mode: CardMode, events: StepEvent[]): StepRow[] {
  const defaults = STEP_KEYS[mode];
  const byIndex = new Map<number, StepEvent>();
  let current = 0;
  let total = defaults.length;
  for (const event of events) {
    byIndex.set(event.index, event);
    current = Math.max(current, event.index);
    if (event.total > 0) total = event.total;
  }
  total = Math.max(total, current + 1);

  const rows: StepRow[] = [];
  for (let index = 0; index < total; index += 1) {
    const event = byIndex.get(index);
    const key = event?.key ?? defaults[index] ?? `step_${index}`;
    const fallback = event?.label ?? key;
    let state: StepState = "pending";
    if (index < current) state = "done";
    else if (index === current) state = "current";
    rows.push({ index, key, label: stepLabel(key, fallback), state });
  }
  return rows;
}

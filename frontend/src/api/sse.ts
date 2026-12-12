import type { JobEvent, LibraryCard, StepEvent } from "./types";

export type JobStatus = "idle" | "running" | "done" | "error";

export interface JobState {
  status: JobStatus;
  reused?: boolean;
  steps: StepEvent[];
  card: LibraryCard | null;
  error: string | null;
}

export const initialJobState: JobState = {
  status: "idle",
  steps: [],
  card: null,
  error: null,
};

export const CONNECTION_LOST_MESSAGE = "The connection was lost before the card was finished.";

/** Parses the data payload of a named server event. Returns null when it is malformed. */
export function parseJobEvent(name: string, data: string): JobEvent | null {
  let payload: unknown;
  try {
    payload = JSON.parse(data);
  } catch {
    return null;
  }
  if (!payload || typeof payload !== "object") return null;
  const obj = payload as Record<string, unknown>;
  if (name === "step" && typeof obj.index === "number" && typeof obj.label === "string") {
    return { type: "step", data: payload as StepEvent };
  }
  if (name === "done" && obj.card && typeof obj.card === "object") {
    return { type: "done", data: { card: obj.card as LibraryCard, ...(obj.reused === true && { reused: true }) } };
  }
  if (name === "error" && typeof obj.message === "string") {
    return { type: "error", data: { message: obj.message } };
  }
  return null;
}

/** Pure state transition for one event. Events after a final event are ignored. */
export function applyJobEvent(state: JobState, event: JobEvent): JobState {
  if (state.status === "done" || state.status === "error") return state;
  switch (event.type) {
    case "step":
      return { ...state, status: "running", steps: [...state.steps, event.data] };
    case "done":
      return { ...state, status: "done", card: event.data.card, ...(event.data.reused && { reused: true }), error: null };
    case "error":
      return { ...state, status: "error", error: event.data.message };
  }
}

/** The subset of EventSource this module needs, so tests can supply a fake. */
export interface EventSourceLike {
  addEventListener(type: string, listener: (event: Event) => void): void;
  close(): void;
}

/**
 * Wires an event source to a callback. Calls `onEvent` for each parsed event and
 * closes the source after `done` or `error`. A connection failure before a final
 * event is reported as an error event. Returns a function that detaches and closes.
 */
export function attachJobStream(
  source: EventSourceLike,
  onEvent: (event: JobEvent) => void,
): () => void {
  let finished = false;

  const finish = () => {
    finished = true;
    source.close();
  };

  const emit = (event: JobEvent) => {
    if (finished) return;
    onEvent(event);
    if (event.type !== "step") finish();
  };

  source.addEventListener("step", (e) => {
    const parsed = parseJobEvent("step", (e as MessageEvent<string>).data);
    if (parsed) emit(parsed);
  });
  source.addEventListener("done", (e) => {
    const parsed = parseJobEvent("done", (e as MessageEvent<string>).data);
    emit(parsed ?? { type: "error", data: { message: "Received an unreadable result." } });
  });
  // "error" is both the server's named event (with data) and the browser's
  // connection failure event (no data).
  source.addEventListener("error", (e) => {
    const data = (e as MessageEvent<unknown>).data;
    if (typeof data === "string") {
      const parsed = parseJobEvent("error", data);
      emit(parsed ?? { type: "error", data: { message: "The job failed." } });
    } else {
      emit({ type: "error", data: { message: CONNECTION_LOST_MESSAGE } });
    }
  });

  return finish;
}

import { describe, expect, it } from "vitest";
import {
  applyJobEvent,
  attachJobStream,
  CONNECTION_LOST_MESSAGE,
  initialJobState,
  parseJobEvent,
  type EventSourceLike,
  type JobState,
} from "./sse";
import type { JobEvent, LibraryCard } from "./types";

class FakeSource implements EventSourceLike {
  closed = false;
  private listeners = new Map<string, ((e: Event) => void)[]>();

  addEventListener(type: string, listener: (e: Event) => void) {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }

  close() {
    this.closed = true;
  }

  emit(type: string, data?: string) {
    const event = data === undefined ? new Event(type) : Object.assign(new Event(type), { data });
    for (const l of this.listeners.get(type) ?? []) l(event);
  }
}

const card = { id: "c1", title: "A card" } as unknown as LibraryCard;
const step = (index: number) => ({ index, total: 4, key: `k${index}`, label: `Step ${index}` });

function run(source: FakeSource): { state: () => JobState } {
  let state: JobState = { ...initialJobState, status: "running" };
  attachJobStream(source, (event: JobEvent) => {
    state = applyJobEvent(state, event);
  });
  return { state: () => state };
}

describe("sse handler", () => {
  it("turns step, step, done into a finished card", () => {
    const source = new FakeSource();
    const run1 = run(source);
    source.emit("step", JSON.stringify(step(1)));
    source.emit("step", JSON.stringify(step(2)));
    expect(run1.state().status).toBe("running");
    source.emit("done", JSON.stringify({ card }));
    expect(run1.state()).toEqual({
      status: "done",
      steps: [step(1), step(2)],
      card,
      error: null,
    });
    expect(source.closed).toBe(true);
  });

  it("sets the error from an error event and closes", () => {
    const source = new FakeSource();
    const r = run(source);
    source.emit("step", JSON.stringify(step(1)));
    source.emit("error", JSON.stringify({ message: "Upstream failed" }));
    expect(r.state().status).toBe("error");
    expect(r.state().error).toBe("Upstream failed");
    expect(source.closed).toBe(true);
  });

  it("sets an error when the stream drops before a final event", () => {
    const source = new FakeSource();
    const r = run(source);
    source.emit("step", JSON.stringify(step(1)));
    source.emit("error");
    expect(r.state().status).toBe("error");
    expect(r.state().error).toBe(CONNECTION_LOST_MESSAGE);
    expect(source.closed).toBe(true);
  });

  it("ignores the connection close that follows a done event", () => {
    const source = new FakeSource();
    const r = run(source);
    source.emit("done", JSON.stringify({ card }));
    source.emit("error");
    expect(r.state().status).toBe("done");
    expect(r.state().error).toBeNull();
  });

  it("ignores malformed step data", () => {
    expect(parseJobEvent("step", "not json")).toBeNull();
    expect(parseJobEvent("step", "{}")).toBeNull();
  });
});

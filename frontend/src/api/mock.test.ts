import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  MOCK_JOB_DURATION_MS,
  MOCK_UNAVAILABLE_MESSAGE,
  MockEventSource,
  mockGetCard,
  mockJobEventsUrl,
  mockListLibrary,
  mockNarrateCard,
  mockStartFollowup,
  mockStartJob,
  mockTranscribeAudio,
  resetMockData,
  runMockJob,
} from "./mock";
import type { JobEvent, LibraryFilters } from "./types";

const all: LibraryFilters = { mode: "all", source: "all", q: "" };

beforeEach(() => {
  resetMockData();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("mock library", () => {
  it("serves four sample cards", async () => {
    expect(await mockListLibrary(all)).toHaveLength(4);
  });

  it("filters by mode", async () => {
    const cards = await mockListLibrary({ ...all, mode: "verify" });
    expect(cards).toHaveLength(2);
    expect(cards.every((card) => card.mode === "verify")).toBe(true);
  });

  it("filters by source", async () => {
    const cards = await mockListLibrary({ ...all, source: "pdf" });
    expect(cards.map((card) => card.call_number)).toEqual(["KAT-004"]);
  });

  it("searches by text, case-insensitively", async () => {
    const cards = await mockListLibrary({ ...all, q: "GREAT WALL" });
    expect(cards.map((card) => card.call_number)).toEqual(["KAT-003"]);
  });

  it("combines filters", async () => {
    expect(await mockListLibrary({ mode: "explain", source: "pdf", q: "" })).toEqual([]);
  });

  it("returns related ids that share a tag", async () => {
    const detail = await mockGetCard("a1000000000000000000000000000001");
    expect(detail.card.call_number).toBe("KAT-001");
    expect(Array.isArray(detail.related_ids)).toBe(true);
    expect(detail.related_ids).not.toContain(detail.card.id);
  });

  it("rejects an unknown card", async () => {
    await expect(mockGetCard("nope")).rejects.toThrow("Card not found");
  });
});

describe("mock unavailable features", () => {
  it("rejects narration and transcription with a friendly message", async () => {
    await expect(mockNarrateCard()).rejects.toThrow(MOCK_UNAVAILABLE_MESSAGE);
    await expect(mockTranscribeAudio()).rejects.toThrow("Not available in mock mode");
  });
});

describe("mock job", () => {
  async function play(mode: "explain" | "verify"): Promise<JobEvent[]> {
    vi.useFakeTimers();
    const id = await mockStartJob({ kind: "json", mode, source_type: "text", content: "Tides follow the moon" });
    const events: JobEvent[] = [];
    runMockJob(id, (event) => events.push(event));
    await vi.advanceTimersByTimeAsync(MOCK_JOB_DURATION_MS);
    return events;
  }

  it("emits four 1-based steps then the card for explain", async () => {
    const events = await play("explain");
    expect(events.map((e) => e.type)).toEqual(["step", "step", "step", "step", "done"]);
    const steps = events.flatMap((e) => (e.type === "step" ? [e.data] : []));
    expect(steps.map((s) => s.index)).toEqual([1, 2, 3, 4]);
    expect(steps.every((s) => s.total === 4)).toBe(true);
    const last = events[4];
    if (last.type !== "done") throw new Error("expected done");
    expect(last.data.card.mode).toBe("explain");
    expect(last.data.card.title).toBe("Tides follow the moon");
    expect(last.data.card.explanation_sections).toBeDefined();
  });

  it("emits five steps then the card for verify", async () => {
    const events = await play("verify");
    expect(events.map((e) => e.type)).toEqual(["step", "step", "step", "step", "step", "done"]);
    const last = events[5];
    if (last.type !== "done") throw new Error("expected done");
    expect(last.data.card.verification_report?.claims).toHaveLength(1);
  });

  it("adds the generated card to the library", async () => {
    await play("explain");
    const cards = await mockListLibrary(all);
    expect(cards).toHaveLength(5);
    expect(cards[0].call_number).toBe("KAT-005");
  });

  it("publishes scholarly follow-ups with mock provenance and keeps reuse on the standard path", async () => {
    vi.useFakeTimers();
    const parent = (await mockListLibrary(all))[0];
    const question = "How does this work?";
    async function follow(research_depth?: "scholarly") {
      const response = await mockStartFollowup(parent.id, { question, mode: "explain", research_depth });
      if (!("job_id" in response)) throw new Error("expected accepted follow-up");
      const events: JobEvent[] = [];
      runMockJob(response.job_id, (event) => events.push(event));
      await vi.advanceTimersByTimeAsync(MOCK_JOB_DURATION_MS);
      const last = events.at(-1);
      if (last?.type !== "done") throw new Error("expected done");
      return last.data;
    }

    const standard = await follow();
    const scholarly = await follow("scholarly");
    expect(standard.card.research_depth).toBe("standard");
    expect(scholarly.card.research_depth).toBe("scholarly");
    expect(scholarly.card.citations[0]).toMatchObject({ evidence_level: "abstract", publication_type: "preprint" });
    expect((await follow()).card.id).toBe(standard.card.id);
  });

  it("does not deliver events after cancel", async () => {
    vi.useFakeTimers();
    const id = await mockStartJob({ kind: "json", mode: "explain", source_type: "text", content: "x" });
    const onEvent = vi.fn();
    const cancel = runMockJob(id, onEvent);
    cancel();
    await vi.advanceTimersByTimeAsync(MOCK_JOB_DURATION_MS);
    expect(onEvent).not.toHaveBeenCalled();
  });

  it("derives card details from an uploaded file", async () => {
    vi.useFakeTimers();
    const file = new File(["x"], "notes.docx");
    const id = await mockStartJob({ kind: "file", mode: "explain", file });
    const events: JobEvent[] = [];
    runMockJob(id, (event) => events.push(event));
    await vi.advanceTimersByTimeAsync(MOCK_JOB_DURATION_MS);
    const last = events[events.length - 1];
    if (last.type !== "done") throw new Error("expected done");
    expect(last.data.card.source_type).toBe("docx");
    expect(last.data.card.source_label).toBe("notes.docx");
  });
});

describe("MockEventSource", () => {
  it("delivers named events with JSON data and stops on close", async () => {
    vi.useFakeTimers();
    const id = await mockStartJob({ kind: "json", mode: "explain", source_type: "text", content: "x" });
    const source = new MockEventSource(mockJobEventsUrl(id));
    const steps: string[] = [];
    source.addEventListener("step", (e) => steps.push((e as MessageEvent<string>).data));
    await vi.advanceTimersByTimeAsync(10);
    expect(JSON.parse(steps[0])).toMatchObject({ index: 1, total: 4 });
    source.close();
    await vi.advanceTimersByTimeAsync(MOCK_JOB_DURATION_MS);
    expect(steps).toHaveLength(1);
  });
});

// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { LibraryCard } from "./api/types.ts";

vi.mock("./api/client.ts", () => ({
  startJob: vi.fn(),
  listLibrary: vi.fn(),
  getCard: vi.fn(),
  getHealth: vi.fn(),
  narrateCard: vi.fn(),
  transcribeAudio: vi.fn(),
  jobEventsUrl: (id: string) => `/api/jobs/${id}/events`,
  ApiError: class ApiError extends Error {},
}));

import * as client from "./api/client.ts";
import App from "./App.tsx";

type Listener = (event: Event) => void;

class FakeEventSource {
  static last: FakeEventSource | null = null;
  listeners = new Map<string, Listener[]>();
  closed = false;

  constructor(public url: string) {
    FakeEventSource.last = this;
  }

  addEventListener(type: string, listener: Listener) {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }

  close() {
    this.closed = true;
  }

  emit(type: string, data: unknown) {
    const event = new MessageEvent(type, { data: JSON.stringify(data) });
    this.listeners.get(type)?.forEach((listener) => listener(event));
  }
}

const makeCard = (id: string, title: string): LibraryCard => ({
  id,
  call_number: `KAT-00${id}`,
  created_at: "2026-12-05T10:00:00Z",
  mode: "explain",
  source_type: "text",
  source_label: "Pasted text",
  title,
  tags: [],
  summary: "A short summary.",
  citations: [],
});

const mocked = vi.mocked(client);

beforeEach(() => {
  vi.stubGlobal("EventSource", FakeEventSource);
  FakeEventSource.last = null;
  mocked.listLibrary.mockResolvedValue([makeCard("1", "Existing specimen")]);
  mocked.getHealth.mockResolvedValue({
    status: "ok",
    library_count: 1,
    services: { nebius: true, tavily: true, elevenlabs: true },
  });
  mocked.getCard.mockImplementation((id: string) =>
    Promise.resolve({ card: makeCard(id, `Card ${id}`), related_ids: [] }),
  );
  mocked.startJob.mockResolvedValue("job-1");
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

async function submitText() {
  await screen.findByText("Existing specimen");
  fireEvent.change(screen.getByLabelText("Text to catalog"), { target: { value: "Why is the sky blue?" } });
  fireEvent.click(screen.getByRole("button", { name: "Explain" }));
  await waitFor(() => expect(FakeEventSource.last).not.toBeNull());
  return FakeEventSource.last as FakeEventSource;
}

describe("App", () => {
  it("opens the sheet for the new card after a done event", async () => {
    render(<App />);
    const source = await submitText();
    expect(mocked.startJob).toHaveBeenCalledTimes(1);

    act(() => source.emit("step", { index: 0, total: 4, key: "read", label: "Reading the source" }));
    expect(await screen.findByLabelText("Indexing progress")).toBeTruthy();

    mocked.listLibrary.mockResolvedValue([makeCard("2", "Fresh specimen"), makeCard("1", "Existing specimen")]);
    act(() => source.emit("done", { card: makeCard("2", "Fresh specimen") }));

    const dialog = await screen.findByRole("dialog");
    expect(dialog.textContent).toContain("Fresh specimen");
    expect(screen.queryByLabelText("Indexing progress")).toBeNull();
    await waitFor(() => expect(mocked.listLibrary.mock.calls.length).toBeGreaterThan(1));
  });

  it("shows the error text and lets the user try again", async () => {
    render(<App />);
    const source = await submitText();

    act(() => source.emit("error", { message: "The page could not be read." }));
    expect(await screen.findByText("The page could not be read.")).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.queryByText("The page could not be read.")).toBeNull());
  });
});

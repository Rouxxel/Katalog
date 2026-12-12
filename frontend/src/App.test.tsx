// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { LibraryCard } from "./api/types.ts";

vi.mock("./api/client.ts", () => ({
  startJob: vi.fn(),
  listLibrary: vi.fn(),
  listFollowups: vi.fn().mockResolvedValue([]),
  startFollowup: vi.fn(),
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
  window.history.replaceState(null, "", "/");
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

describe("public follow-ups", () => {
  async function openForm() {
    window.innerWidth = 480;
    window.matchMedia = ((q: string) => ({ matches: q.includes("reduce") })) as typeof window.matchMedia;
    window.history.replaceState(null, "", "/?book=parent");
    render(<App />);
    const contents = await screen.findByRole("button", { name: /Follow up/ });
    fireEvent.click(contents);
    return screen.getByLabelText("Ask a question about this book");
  }
  it("offers a separate, prefilled book without submitting the private draft", async () => {
    mocked.startFollowup.mockResolvedValue({ decision: "new_book" });
    const field = await openForm();
    const dialog = within(screen.getByRole("dialog"));
    const depth = dialog.getByRole<HTMLSelectElement>("combobox", { name: "Research depth" });
    expect(depth.value).toBe("standard");
    fireEvent.change(depth, { target: { value: "scholarly" } });
    fireEvent.change(field, { target: { value: "A separate topic" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask follow-up" }));
    expect(await screen.findByRole("button", { name: "Revise question" })).toBeTruthy();
    expect(mocked.startFollowup).toHaveBeenCalledWith("parent", {
      question: "A separate topic", mode: "explain", research_depth: "scholarly",
    });
    fireEvent.click(screen.getByRole("button", { name: "Start a new book" }));
    expect((screen.getByLabelText("Text to catalog") as HTMLTextAreaElement).value).toBe("A separate topic");
    expect(mocked.startJob).not.toHaveBeenCalled();
    expect(window.location.search).toBe("");
    expect(screen.getByRole<HTMLSelectElement>("combobox", { name: "Research depth" }).value).toBe("scholarly");
    fireEvent.click(screen.getByRole("button", { name: "Explain" }));
    expect(mocked.startJob).toHaveBeenCalledWith({
      kind: "json", mode: "explain", source_type: "text", content: "A separate topic", research_depth: "scholarly",
    });
  });
  it("retains the original book ID when following up on a published answer", async () => {
    const child = makeCard("child", "A published answer");
    mocked.listFollowups.mockResolvedValue([child]);
    mocked.startFollowup.mockResolvedValue({ job_id: "follow-up-job" });
    await openForm();
    fireEvent.click(await screen.findByRole("button", { name: child.title }));
    await screen.findByRole("heading", { name: child.title });
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    fireEvent.change(screen.getByLabelText("Ask a question about this book"), { target: { value: "How does that work?" } });
    fireEvent.click(screen.getByRole("button", { name: "Ask follow-up" }));
    expect(mocked.startFollowup).toHaveBeenCalledWith("parent", { context_card_id: "child", question: "How does that work?", mode: "explain" });
    await waitFor(() => expect(FakeEventSource.last).not.toBeNull());
    act(() => FakeEventSource.last?.emit("done", { card: makeCard("third", "Further evidence"), reused: true }));
    await screen.findByRole("heading", { name: "Further evidence" });
    expect(screen.getByText("Existing book reused")).toBeTruthy();
    expect(window.location.search).toBe("?book=parent");

    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    fireEvent.click(screen.getByRole("button", { name: "Return to the original book" }));
    expect(screen.getByLabelText("Ask a question about this book")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Return to the original book" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(screen.getByRole("heading", { name: "Sources" })).toBeTruthy();
    expect(screen.getByText("No sources cited.")).toBeTruthy();
  });
});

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

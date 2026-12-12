// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../../api/client.ts";
import type { LibraryCard } from "../../api/types.ts";
import { AudioPill } from "./AudioPill.tsx";
import { SpecimenCard } from "./SpecimenCard.tsx";

const narrateCard = vi.hoisted(() => vi.fn());

vi.mock("../../api/client.ts", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../api/client.ts")>();
  return { ...actual, narrateCard };
});

class FakeAudio {
  static instances: FakeAudio[] = [];
  src: string;
  paused = true;
  play = vi.fn(() => {
    this.paused = false;
    return Promise.resolve();
  });
  pause = vi.fn(() => {
    this.paused = true;
  });
  private listeners: Record<string, Array<() => void>> = {};

  constructor(src: string) {
    this.src = src;
    FakeAudio.instances.push(this);
  }

  addEventListener(name: string, fn: () => void) {
    (this.listeners[name] ??= []).push(fn);
  }

  removeEventListener() {}
}

beforeEach(() => {
  FakeAudio.instances = [];
  narrateCard.mockReset();
  narrateCard.mockImplementation((id: string) =>
    Promise.resolve({ audio_url: `/static/audio/${id}.mp3` }),
  );
  vi.stubGlobal("Audio", FakeAudio);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const card: LibraryCard = {
  id: "1",
  call_number: "KAT-001",
  created_at: "2026-12-05T10:00:00Z",
  mode: "explain",
  source_type: "text",
  source_label: "Pasted text",
  title: "How tides work",
  tags: [],
  summary: "The moon pulls on the sea.",
  citations: [],
};

describe("AudioPill", () => {
  it("requests narration on first click, plays, and pauses on second click", async () => {
    render(<AudioPill card={{ id: "1" }} />);
    const button = screen.getByRole("button", { name: "Listen to Archivist" });
    expect(button.getAttribute("aria-pressed")).toBe("false");

    fireEvent.click(button);
    await waitFor(() => expect(button.getAttribute("aria-pressed")).toBe("true"));
    expect(narrateCard).toHaveBeenCalledWith("1");
    expect(FakeAudio.instances).toHaveLength(1);
    expect(FakeAudio.instances[0].src).toBe("/static/audio/1.mp3");
    expect(FakeAudio.instances[0].play).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId("waveform")).toBeTruthy();

    fireEvent.click(button);
    await waitFor(() => expect(button.getAttribute("aria-pressed")).toBe("false"));
    expect(FakeAudio.instances[0].pause).toHaveBeenCalled();
  });

  it("shows a loading state while the narration is requested", async () => {
    let resolve: (value: { audio_url: string }) => void = () => {};
    narrateCard.mockReturnValue(new Promise((r) => (resolve = r)));
    render(<AudioPill card={{ id: "1" }} />);
    const button = screen.getByRole("button", { name: "Listen to Archivist" });
    fireEvent.click(button);
    await waitFor(() => expect(button.getAttribute("aria-busy")).toBe("true"));
    resolve({ audio_url: "/static/audio/1.mp3" });
    await waitFor(() => expect(button.getAttribute("aria-pressed")).toBe("true"));
  });

  it("pauses the first pill when a second one starts", async () => {
    render(
      <>
        <AudioPill card={{ id: "a" }} />
        <AudioPill card={{ id: "b" }} />
      </>,
    );
    const [first, second] = screen.getAllByRole("button", { name: "Listen to Archivist" });
    fireEvent.click(first);
    await waitFor(() => expect(first.getAttribute("aria-pressed")).toBe("true"));
    fireEvent.click(second);
    await waitFor(() => expect(second.getAttribute("aria-pressed")).toBe("true"));
    expect(first.getAttribute("aria-pressed")).toBe("false");
    expect(FakeAudio.instances[0].pause).toHaveBeenCalled();
  });

  it("shows the error text when the request fails", async () => {
    narrateCard.mockRejectedValue(new ApiError("speech down", 503));
    render(<AudioPill card={{ id: "1" }} />);
    fireEvent.click(screen.getByRole("button", { name: "Listen to Archivist" }));
    await waitFor(() => expect(screen.getByRole("status").textContent).toBe("Narration unavailable"));
    expect(FakeAudio.instances).toHaveLength(0);
  });

  it("resolves even a previously generated URL before playback", async () => {
    render(<AudioPill card={{ id: "1", audio_url: "/static/audio/1.mp3" }} />);
    const button = screen.getByRole("button", { name: "Listen to Archivist" });
    fireEvent.click(button);
    await waitFor(() => expect(button.getAttribute("aria-pressed")).toBe("true"));
    expect(narrateCard).toHaveBeenCalledWith("1");
    expect(FakeAudio.instances[0].src).toBe("/static/audio/1.mp3");
  });

  it("does not open the card when the pill is clicked or activated by keyboard", async () => {
    const onOpen = vi.fn();
    render(<SpecimenCard card={card} onOpen={onOpen} />);
    const button = screen.getByRole("button", { name: "Listen to Archivist" });
    fireEvent.keyDown(button, { key: "Enter" });
    fireEvent.keyDown(button, { key: " " });
    fireEvent.click(button);
    await waitFor(() => expect(button.getAttribute("aria-pressed")).toBe("true"));
    expect(onOpen).not.toHaveBeenCalled();
  });
});

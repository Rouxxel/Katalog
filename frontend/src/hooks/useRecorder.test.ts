// @vitest-environment jsdom
import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { transcribeAudio } from "../api/client.ts";
import { MAX_RECORDING_MS, isRecordingSupported, useRecorder } from "./useRecorder.ts";

vi.mock("../api/client.ts", () => ({ transcribeAudio: vi.fn() }));

class FakeRecorder {
  static instances: FakeRecorder[] = [];
  static isTypeSupported = vi.fn((type: string) => type === "audio/webm");
  state: "inactive" | "recording" = "inactive";
  mimeType: string;
  ondataavailable: ((e: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  constructor(
    public stream: MediaStream,
    public options?: { mimeType?: string },
  ) {
    this.mimeType = options?.mimeType ?? "";
    FakeRecorder.instances.push(this);
  }
  start() {
    this.state = "recording";
  }
  stop() {
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob(["abc"], { type: "audio/webm" }) });
    this.onstop?.();
  }
}

const track = { stop: vi.fn() };
const getUserMedia = vi.fn();
const transcribe = vi.mocked(transcribeAudio);

beforeEach(() => {
  FakeRecorder.instances = [];
  track.stop.mockClear();
  getUserMedia.mockReset();
  getUserMedia.mockResolvedValue({ getTracks: () => [track] });
  transcribe.mockReset();
  vi.stubGlobal("MediaRecorder", FakeRecorder);
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "mediaDevices");
});

describe("useRecorder", () => {
  it("records, uploads once and reports the transcript", async () => {
    transcribe.mockResolvedValue({ transcript: "  hello there " });
    const onTranscript = vi.fn();
    const { result } = renderHook(() => useRecorder({ onTranscript }));

    await act(() => result.current.start());
    expect(result.current.state).toBe("recording");
    expect(FakeRecorder.instances[0].options?.mimeType).toBe("audio/webm");

    act(() => result.current.stop());
    expect(result.current.state).toBe("transcribing");
    await waitFor(() => expect(result.current.state).toBe("idle"));

    expect(transcribe).toHaveBeenCalledTimes(1);
    expect(transcribe.mock.calls[0][0]).toBeInstanceOf(Blob);
    expect(onTranscript).toHaveBeenCalledWith("hello there");
    expect(track.stop).toHaveBeenCalled();
  });

  it("explains a denied microphone permission", async () => {
    getUserMedia.mockRejectedValue(new DOMException("denied", "NotAllowedError"));
    const { result } = renderHook(() => useRecorder({ onTranscript: vi.fn() }));
    await act(() => result.current.start());
    expect(result.current.error).toMatch(/denied/);
    expect(result.current.state).toBe("idle");
  });

  it("explains a missing microphone", async () => {
    getUserMedia.mockRejectedValue(new DOMException("none", "NotFoundError"));
    const { result } = renderHook(() => useRecorder({ onTranscript: vi.fn() }));
    await act(() => result.current.start());
    expect(result.current.error).toMatch(/No microphone/);
  });

  it("shows a message when transcription fails", async () => {
    transcribe.mockRejectedValue(new Error("Service unavailable"));
    const onTranscript = vi.fn();
    const { result } = renderHook(() => useRecorder({ onTranscript }));
    await act(() => result.current.start());
    act(() => result.current.stop());
    await waitFor(() => expect(result.current.state).toBe("idle"));
    expect(result.current.error).toMatch(/Transcription failed\. Service unavailable/);
    expect(onTranscript).not.toHaveBeenCalled();
  });

  it("stops the tracks and skips the upload when unmounted mid-recording", async () => {
    const { result, unmount } = renderHook(() => useRecorder({ onTranscript: vi.fn() }));
    await act(() => result.current.start());
    unmount();
    expect(track.stop).toHaveBeenCalled();
    expect(transcribe).not.toHaveBeenCalled();
  });

  it("auto-stops after the maximum duration", async () => {
    transcribe.mockResolvedValue({ transcript: "long" });
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    const { result } = renderHook(() => useRecorder({ onTranscript: vi.fn() }));
    await act(() => result.current.start());
    act(() => {
      vi.advanceTimersByTime(MAX_RECORDING_MS);
    });
    expect(FakeRecorder.instances[0].state).toBe("inactive");
    expect(result.current.state).toBe("transcribing");
  });

  it("reports unsupported browsers", () => {
    vi.stubGlobal("MediaRecorder", undefined);
    expect(isRecordingSupported()).toBe(false);
  });
});

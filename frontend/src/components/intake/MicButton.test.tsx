// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { transcribeAudio } from "../../api/client.ts";
import { IntakeDesk } from "./IntakeDesk.tsx";
import { MicButton } from "./MicButton.tsx";

vi.mock("../../api/client.ts", () => ({ transcribeAudio: vi.fn() }));

class FakeRecorder {
  static isTypeSupported = () => true;
  state: "inactive" | "recording" = "inactive";
  mimeType = "audio/webm";
  ondataavailable: ((e: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  start() {
    this.state = "recording";
  }
  stop() {
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob(["abc"]) });
    this.onstop?.();
  }
}

const track = { stop: vi.fn() };
const getUserMedia = vi.fn();
const transcribe = vi.mocked(transcribeAudio);

beforeEach(() => {
  track.stop.mockClear();
  getUserMedia.mockReset();
  getUserMedia.mockResolvedValue({ getTracks: () => [track] });
  transcribe.mockReset();
  vi.stubGlobal("MediaRecorder", FakeRecorder);
  Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "mediaDevices");
});

describe("MicButton", () => {
  it("is hidden when MediaRecorder is missing", () => {
    vi.stubGlobal("MediaRecorder", undefined);
    const { container } = render(<MicButton onTranscript={() => {}} />);
    expect(container.firstChild).toBeNull();
  });

  it("is hidden when mediaDevices is missing", () => {
    Reflect.deleteProperty(navigator, "mediaDevices");
    const { container } = render(<MicButton onTranscript={() => {}} />);
    expect(container.firstChild).toBeNull();
  });

  it("shows the recording and transcribing states", async () => {
    let resolve: (value: { transcript: string }) => void = () => {};
    transcribe.mockReturnValue(new Promise((r) => (resolve = r)));
    const onTranscript = vi.fn();
    render(<MicButton onTranscript={onTranscript} />);

    fireEvent.click(screen.getByRole("button", { name: "Dictate with microphone" }));
    const stopBtn = await screen.findByRole("button", { name: "Stop recording" });
    expect(stopBtn.getAttribute("aria-pressed")).toBe("true");
    expect(stopBtn.className).toContain("mic-recording");

    fireEvent.click(stopBtn);
    expect(await screen.findByText("Transcribing...")).toBeTruthy();
    resolve({ transcript: "done" });
    await waitFor(() => expect(onTranscript).toHaveBeenCalledWith("done"));
  });

  it("shows a message when permission is denied", async () => {
    getUserMedia.mockRejectedValue(new DOMException("no", "NotAllowedError"));
    render(<MicButton onTranscript={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Dictate with microphone" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/denied/);
  });

  it("stops the tracks when unmounted while recording", async () => {
    const { unmount } = render(<MicButton onTranscript={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Dictate with microphone" }));
    await screen.findByRole("button", { name: "Stop recording" });
    unmount();
    expect(track.stop).toHaveBeenCalled();
    expect(transcribe).not.toHaveBeenCalled();
  });
});

describe("IntakeDesk with the microphone", () => {
  it("fills the text tab and submits as voice while unedited", async () => {
    transcribe.mockResolvedValue({ transcript: "photosynthesis feeds the world" });
    const onSubmit = vi.fn();
    render(<IntakeDesk onSubmit={onSubmit} busy={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Dictate with microphone" }));
    fireEvent.click(await screen.findByRole("button", { name: "Stop recording" }));
    await waitFor(() =>
      expect((screen.getByLabelText("Text to catalog") as HTMLTextAreaElement).value).toBe(
        "photosynthesis feeds the world",
      ),
    );
    expect(transcribe).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Explain" }));
    expect(onSubmit).toHaveBeenCalledWith({
      kind: "json",
      mode: "explain",
      source_type: "voice",
      content: "photosynthesis feeds the world",
    });
  });

  it("switches back to the text source once the transcript is edited", async () => {
    transcribe.mockResolvedValue({ transcript: "photosynthesis feeds the world" });
    const onSubmit = vi.fn();
    render(<IntakeDesk onSubmit={onSubmit} busy={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Dictate with microphone" }));
    fireEvent.click(await screen.findByRole("button", { name: "Stop recording" }));
    await waitFor(() =>
      expect((screen.getByLabelText("Text to catalog") as HTMLTextAreaElement).value).not.toBe(""),
    );
    fireEvent.change(screen.getByLabelText("Text to catalog"), {
      target: { value: "photosynthesis feeds the whole world" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Explain" }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ source_type: "text" }));
  });
});

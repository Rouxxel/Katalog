// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { IntakeDesk } from "./IntakeDesk.tsx";

vi.mock("../../hooks/useRecorder.ts", () => ({ isRecordingSupported: () => true }));
vi.mock("./MicButton.tsx", () => ({
  MicButton: ({ onTranscript }: { onTranscript: (text: string) => void }) => (
    <button type="button" onClick={() => onTranscript("spoken words")}>
      fake mic
    </button>
  ),
}));

const NOTE_LABEL = "Your question or context (optional)";

afterEach(cleanup);

describe("IntakeDesk", () => {
  it("toggles aria-pressed when the mode changes", () => {
    render(<IntakeDesk onSubmit={() => {}} busy={false} />);
    const explain = screen.getByRole("button", { name: /Teach me this/ });
    const verify = screen.getByRole("button", { name: /Fact-check this/ });
    expect(explain.getAttribute("aria-pressed")).toBe("true");
    expect(verify.getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(verify);
    expect(explain.getAttribute("aria-pressed")).toBe("false");
    expect(verify.getAttribute("aria-pressed")).toBe("true");
  });

  it("disables submit while empty and follows the mode label", () => {
    render(<IntakeDesk onSubmit={() => {}} busy={false} />);
    const submit = screen.getByRole("button", { name: "Explain", description: "" }) as HTMLButtonElement;
    expect(submit.type).toBe("submit");
    expect(submit.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Text to catalog"), { target: { value: "hello" } });
    expect(submit.disabled).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: /Fact-check this/ }));
    expect(screen.getByRole("button", { name: "Verify" }).getAttribute("type")).toBe("submit");
  });

  it("disables submit while busy", () => {
    const onSubmit = vi.fn();
    const { container } = render(<IntakeDesk onSubmit={onSubmit} busy={true} />);
    const submit = container.querySelector<HTMLButtonElement>("button[type=submit]");
    expect(submit?.disabled).toBe(true);
  });

  it("submits a text request", () => {
    const onSubmit = vi.fn();
    const { container } = render(<IntakeDesk onSubmit={onSubmit} busy={false} />);
    fireEvent.change(screen.getByLabelText("Text to catalog"), { target: { value: "hello" } });
    fireEvent.submit(container.querySelector("form") as HTMLFormElement);
    expect(onSubmit).toHaveBeenCalledWith({
      kind: "json",
      mode: "explain",
      source_type: "text",
      content: "hello",
    });
  });

  it("submits a web link and rejects non-http links", () => {
    const onSubmit = vi.fn();
    const { container } = render(<IntakeDesk onSubmit={onSubmit} busy={false} />);
    fireEvent.click(screen.getByRole("tab", { name: "Web article" }));
    const field = screen.getByLabelText("Article link");
    fireEvent.change(field, { target: { value: "ftp://example.org" } });
    fireEvent.submit(container.querySelector("form") as HTMLFormElement);
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toBeTruthy();
    fireEvent.change(field, { target: { value: "https://example.org/a" } });
    fireEvent.submit(container.querySelector("form") as HTMLFormElement);
    expect(onSubmit).toHaveBeenCalledWith({
      kind: "json",
      mode: "explain",
      source_type: "url",
      content: "https://example.org/a",
    });
  });

  it("shows a .docx message for a .doc upload", () => {
    const { container } = render(<IntakeDesk onSubmit={() => {}} busy={false} />);
    fireEvent.click(screen.getByRole("tab", { name: "Document" }));
    const input = container.querySelector<HTMLInputElement>("input[type=file]") as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(["x"], "old.doc")] } });
    expect(screen.getByRole("alert").textContent).toContain(".docx");
  });

  it("shows the note field on the web, YouTube and document tabs but not on text", () => {
    render(<IntakeDesk onSubmit={() => {}} busy={false} />);
    expect(screen.queryByLabelText(NOTE_LABEL)).toBeNull();
    for (const name of ["Web article", "YouTube", "Document"]) {
      fireEvent.click(screen.getByRole("tab", { name }));
      expect(screen.getByLabelText(NOTE_LABEL)).toBeTruthy();
    }
    fireEvent.click(screen.getByRole("tab", { name: "Text" }));
    expect(screen.queryByLabelText(NOTE_LABEL)).toBeNull();
  });

  it("sends a trimmed note with a link and leaves it out when blank", () => {
    const onSubmit = vi.fn();
    const { container } = render(<IntakeDesk onSubmit={onSubmit} busy={false} />);
    fireEvent.click(screen.getByRole("tab", { name: "YouTube" }));
    fireEvent.change(screen.getByLabelText("YouTube link"), { target: { value: "https://youtu.be/abc" } });
    fireEvent.change(screen.getByLabelText(NOTE_LABEL), { target: { value: "  What is the main claim?  " } });
    fireEvent.submit(container.querySelector("form") as HTMLFormElement);
    expect(onSubmit).toHaveBeenLastCalledWith({
      kind: "json",
      mode: "explain",
      source_type: "youtube",
      content: "https://youtu.be/abc",
      note: "What is the main claim?",
    });
    fireEvent.change(screen.getByLabelText(NOTE_LABEL), { target: { value: "   " } });
    fireEvent.submit(container.querySelector("form") as HTMLFormElement);
    expect(onSubmit).toHaveBeenLastCalledWith({
      kind: "json",
      mode: "explain",
      source_type: "youtube",
      content: "https://youtu.be/abc",
    });
  });

  it("sends the note with a document", () => {
    const onSubmit = vi.fn();
    const { container } = render(<IntakeDesk onSubmit={onSubmit} busy={false} />);
    fireEvent.click(screen.getByRole("tab", { name: "Document" }));
    const input = container.querySelector<HTMLInputElement>("input[type=file]") as HTMLInputElement;
    const file = new File(["x"], "paper.pdf", { type: "application/pdf" });
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.change(screen.getByLabelText(NOTE_LABEL), { target: { value: "Focus on the method" } });
    fireEvent.submit(container.querySelector("form") as HTMLFormElement);
    expect(onSubmit).toHaveBeenCalledWith({ kind: "file", mode: "explain", file, note: "Focus on the method" });
  });

  it("does not send a note typed on another tab with a text request", () => {
    const onSubmit = vi.fn();
    const { container } = render(<IntakeDesk onSubmit={onSubmit} busy={false} />);
    fireEvent.click(screen.getByRole("tab", { name: "Web article" }));
    fireEvent.change(screen.getByLabelText(NOTE_LABEL), { target: { value: "a question" } });
    fireEvent.click(screen.getByRole("tab", { name: "Text" }));
    fireEvent.change(screen.getByLabelText("Text to catalog"), { target: { value: "hello" } });
    fireEvent.submit(container.querySelector("form") as HTMLFormElement);
    expect(onSubmit).toHaveBeenCalledWith({ kind: "json", mode: "explain", source_type: "text", content: "hello" });
  });

  it("fills the note from dictation and caps it at 1000 characters", () => {
    render(<IntakeDesk onSubmit={() => {}} busy={false} />);
    fireEvent.click(screen.getByRole("tab", { name: "Web article" }));
    const note = screen.getByLabelText(NOTE_LABEL) as HTMLTextAreaElement;
    expect(note.maxLength).toBe(1000);
    fireEvent.click(screen.getByRole("button", { name: "fake mic" }));
    expect(note.value).toBe("spoken words");
    fireEvent.click(screen.getByRole("button", { name: "fake mic" }));
    expect(note.value).toBe("spoken words spoken words");
  });

  it("has an Image tab that accepts image files and shows the note field with its mic", () => {
    const { container } = render(<IntakeDesk onSubmit={() => {}} busy={false} />);
    fireEvent.click(screen.getByRole("tab", { name: "Image" }));
    const input = container.querySelector<HTMLInputElement>("input[type=file]") as HTMLInputElement;
    expect(input.accept).toBe(".png,.jpg,.jpeg,.webp,.gif");
    expect(screen.getByText(/Drop an image here/)).toBeTruthy();
    expect(screen.getByLabelText(NOTE_LABEL)).toBeTruthy();
    expect(screen.getByRole("button", { name: "fake mic" })).toBeTruthy();
  });

  it("submits a chosen image with the note", () => {
    const onSubmit = vi.fn();
    const { container } = render(<IntakeDesk onSubmit={onSubmit} busy={false} />);
    fireEvent.click(screen.getByRole("tab", { name: "Image" }));
    const input = container.querySelector<HTMLInputElement>("input[type=file]") as HTMLInputElement;
    const file = new File(["x"], "chart.png", { type: "image/png" });
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.change(screen.getByLabelText(NOTE_LABEL), { target: { value: "Is this accurate?" } });
    fireEvent.submit(container.querySelector("form") as HTMLFormElement);
    expect(onSubmit).toHaveBeenCalledWith({ kind: "file", mode: "explain", file, note: "Is this accurate?" });
  });

  it("rejects an SVG on the Image tab with a message", () => {
    const onSubmit = vi.fn();
    const { container } = render(<IntakeDesk onSubmit={onSubmit} busy={false} />);
    fireEvent.click(screen.getByRole("tab", { name: "Image" }));
    const input = container.querySelector<HTMLInputElement>("input[type=file]") as HTMLInputElement;
    fireEvent.change(input, { target: { files: [new File(["<svg/>"], "logo.svg", { type: "image/svg+xml" })] } });
    expect(screen.getByRole("alert").textContent).toMatch(/SVG images are not supported/);
    expect((container.querySelector("button[type=submit]") as HTMLButtonElement).disabled).toBe(true);
  });

  it("renders the mic slot beside the textarea", () => {
    render(<IntakeDesk onSubmit={() => {}} busy={false} micSlot={<span>mic here</span>} />);
    expect(screen.getByText("mic here")).toBeTruthy();
  });
});

import { describe, expect, it } from "vitest";
import {
  MAX_FILE_BYTES,
  MAX_TEXT_CHARS,
  buildIntakeRequest,
  isIntakeEmpty,
  validateFile,
  validateImage,
  validateUrl,
} from "./intake.ts";

function fileOf(name: string, size = 100): File {
  const file = new File(["x"], name);
  Object.defineProperty(file, "size", { value: size });
  return file;
}

const empty = { text: "", url: "", file: null };

describe("validation", () => {
  it("rejects empty text", () => {
    const result = buildIntakeRequest("text", "explain", { ...empty, text: "   " });
    expect(result.ok).toBe(false);
  });

  it("rejects text over the limit", () => {
    const result = buildIntakeRequest("text", "explain", { ...empty, text: "a".repeat(MAX_TEXT_CHARS + 1) });
    expect(result.ok).toBe(false);
  });

  it("accepts text at the limit", () => {
    const result = buildIntakeRequest("text", "explain", { ...empty, text: "a".repeat(MAX_TEXT_CHARS) });
    expect(result.ok).toBe(true);
  });

  it("requires http or https URLs", () => {
    expect(validateUrl("https://example.org/a").ok).toBe(true);
    expect(validateUrl("http://example.org").ok).toBe(true);
    expect(validateUrl("ftp://example.org").ok).toBe(false);
    expect(validateUrl("javascript:alert(1)").ok).toBe(false);
    expect(validateUrl("not a url").ok).toBe(false);
    expect(validateUrl("").ok).toBe(false);
  });

  it("rejects .doc with a message mentioning .docx", () => {
    const result = validateFile(fileOf("old.doc"));
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.message).toContain(".docx");
  });

  it("rejects other extensions, empty and oversized files", () => {
    expect(validateFile(fileOf("a.txt")).ok).toBe(false);
    expect(validateFile(fileOf("a.pdf", MAX_FILE_BYTES + 1)).ok).toBe(false);
    expect(validateFile(fileOf("a.pdf", 0)).ok).toBe(false);
    expect(validateFile(null).ok).toBe(false);
  });

  it("accepts pdf and docx up to 10 MB, case-insensitive", () => {
    expect(validateFile(fileOf("a.PDF", MAX_FILE_BYTES)).ok).toBe(true);
    expect(validateFile(fileOf("b.docx")).ok).toBe(true);
  });
});

describe("validateImage", () => {
  it("accepts png, jpg, jpeg, webp and gif in any case", () => {
    for (const name of ["a.png", "b.JPG", "c.jpeg", "d.webp", "e.GIF"]) {
      expect(validateImage(fileOf(name)).ok).toBe(true);
    }
  });

  it("rejects svg by extension or type with a clear message", () => {
    const byName = validateImage(fileOf("logo.svg"));
    expect(byName).toMatchObject({ ok: false });
    expect(!byName.ok && byName.message).toMatch(/SVG images are not supported/);
    const byType = new File(["x"], "logo.png", { type: "image/svg+xml" });
    expect(validateImage(byType).ok).toBe(false);
  });

  it("rejects other types, empty, oversized and missing files", () => {
    expect(validateImage(fileOf("a.pdf")).ok).toBe(false);
    expect(validateImage(fileOf("a.png", 0)).ok).toBe(false);
    expect(validateImage(fileOf("a.png", MAX_FILE_BYTES + 1)).ok).toBe(false);
    expect(validateImage(null).ok).toBe(false);
  });

  it("builds a file request and tracks emptiness on the image tab", () => {
    const file = fileOf("a.png");
    expect(buildIntakeRequest("image", "verify", { ...empty, file })).toEqual({
      ok: true,
      value: { kind: "file", mode: "verify", file },
    });
    expect(isIntakeEmpty("image", empty)).toBe(true);
    expect(isIntakeEmpty("image", { ...empty, file })).toBe(false);
  });
});

describe("buildIntakeRequest", () => {
  for (const mode of ["explain", "verify"] as const) {
    it(`builds text request in ${mode} mode`, () => {
      const result = buildIntakeRequest("text", mode, { ...empty, text: "  hello  " });
      expect(result).toEqual({
        ok: true,
        value: { kind: "json", mode, source_type: "text", content: "hello" },
      });
    });

    it(`builds web request in ${mode} mode`, () => {
      const result = buildIntakeRequest("web", mode, { ...empty, url: " https://example.org/post " });
      expect(result).toEqual({
        ok: true,
        value: { kind: "json", mode, source_type: "url", content: "https://example.org/post" },
      });
    });

    it(`builds youtube request in ${mode} mode`, () => {
      const result = buildIntakeRequest("youtube", mode, { ...empty, url: "https://youtu.be/abc" });
      expect(result).toEqual({
        ok: true,
        value: { kind: "json", mode, source_type: "youtube", content: "https://youtu.be/abc" },
      });
    });

    it(`builds document request in ${mode} mode`, () => {
      const file = fileOf("paper.pdf");
      const result = buildIntakeRequest("document", mode, { ...empty, file });
      expect(result).toEqual({ ok: true, value: { kind: "file", mode, file } });
    });
  }

  it("uses the voice source type for an unedited transcript", () => {
    const result = buildIntakeRequest("text", "explain", { ...empty, text: "spoken words", voice: true });
    expect(result).toEqual({
      ok: true,
      value: { kind: "json", mode: "explain", source_type: "voice", content: "spoken words" },
    });
  });

  it("ignores the voice flag on other tabs", () => {
    const result = buildIntakeRequest("web", "explain", { ...empty, url: "https://a.org", voice: true });
    expect(result).toMatchObject({ ok: true, value: { source_type: "url" } });
  });

  it("ignores inputs from inactive tabs", () => {
    const result = buildIntakeRequest("web", "verify", { text: "", url: "https://a.org", file: null });
    expect(result.ok).toBe(true);
  });
});

describe("isIntakeEmpty", () => {
  it("checks only the active tab", () => {
    expect(isIntakeEmpty("text", { ...empty, url: "https://a.org" })).toBe(true);
    expect(isIntakeEmpty("text", { ...empty, text: "x" })).toBe(false);
    expect(isIntakeEmpty("youtube", empty)).toBe(true);
    expect(isIntakeEmpty("document", { ...empty, file: fileOf("a.pdf") })).toBe(false);
  });
});

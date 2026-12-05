import type { CardMode, IntakeRequest } from "../api/types.ts";

export type IntakeTab = "text" | "web" | "youtube" | "document" | "image";

export const MAX_TEXT_CHARS = 6000;
export const MAX_FILE_BYTES = 10 * 1024 * 1024;
export const IMAGE_EXTENSIONS = [".png", ".jpg", ".jpeg", ".webp", ".gif"];

export type Validated<T> = { ok: true; value: T } | { ok: false; message: string };

export interface IntakeInput {
  text: string;
  url: string;
  file: File | null;
  /** True while the text is still the unedited voice transcript. */
  voice?: boolean;
}

export function isUrlTab(tab: IntakeTab): boolean {
  return tab === "web" || tab === "youtube";
}

export function validateText(text: string): Validated<string> {
  const trimmed = text.trim();
  if (trimmed.length === 0) return { ok: false, message: "Enter some text to catalog." };
  if (trimmed.length > MAX_TEXT_CHARS) {
    return { ok: false, message: `Text is limited to ${MAX_TEXT_CHARS} characters.` };
  }
  return { ok: true, value: trimmed };
}

export function validateUrl(raw: string): Validated<string> {
  const trimmed = raw.trim();
  if (trimmed.length === 0) return { ok: false, message: "Enter a link." };
  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    return { ok: false, message: "Enter a full link starting with http:// or https://." };
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return { ok: false, message: "Only http:// and https:// links are supported." };
  }
  return { ok: true, value: trimmed };
}

export function validateFile(file: File | null): Validated<File> {
  if (!file) return { ok: false, message: "Choose a document to upload." };
  const name = file.name.toLowerCase();
  if (name.endsWith(".doc")) {
    return { ok: false, message: "Old .doc files are not supported. Save the file as .docx and try again." };
  }
  if (!name.endsWith(".pdf") && !name.endsWith(".docx")) {
    return { ok: false, message: "Only .pdf and .docx documents are supported." };
  }
  if (file.size > MAX_FILE_BYTES) {
    return { ok: false, message: "The document is larger than 10 MB." };
  }
  if (file.size === 0) return { ok: false, message: "The document is empty." };
  return { ok: true, value: file };
}

export function validateImage(file: File | null): Validated<File> {
  if (!file) return { ok: false, message: "Choose an image to upload." };
  const name = file.name.toLowerCase();
  if (name.endsWith(".svg") || file.type === "image/svg+xml") {
    return { ok: false, message: "SVG images are not supported. Upload a PNG, JPG, WEBP or GIF." };
  }
  if (!IMAGE_EXTENSIONS.some((extension) => name.endsWith(extension))) {
    return { ok: false, message: "Only .png, .jpg, .jpeg, .webp and .gif images are supported." };
  }
  if (file.size > MAX_FILE_BYTES) return { ok: false, message: "The image is larger than 10 MB." };
  if (file.size === 0) return { ok: false, message: "The image is empty." };
  return { ok: true, value: file };
}

/** Validates the active tab's input and builds the request for the API. */
export function buildIntakeRequest(
  tab: IntakeTab,
  mode: CardMode,
  input: IntakeInput,
): Validated<IntakeRequest> {
  switch (tab) {
    case "text": {
      const result = validateText(input.text);
      if (!result.ok) return result;
      return {
        ok: true,
        value: { kind: "json", mode, source_type: input.voice ? "voice" : "text", content: result.value },
      };
    }
    case "web":
    case "youtube": {
      const result = validateUrl(input.url);
      if (!result.ok) return result;
      return {
        ok: true,
        value: {
          kind: "json",
          mode,
          source_type: tab === "web" ? "url" : "youtube",
          content: result.value,
        },
      };
    }
    case "document": {
      const result = validateFile(input.file);
      if (!result.ok) return result;
      return { ok: true, value: { kind: "file", mode, file: result.value } };
    }
    case "image": {
      const result = validateImage(input.file);
      if (!result.ok) return result;
      return { ok: true, value: { kind: "file", mode, file: result.value } };
    }
  }
}

/** True when the active tab has nothing entered yet (submit stays disabled). */
export function isIntakeEmpty(tab: IntakeTab, input: IntakeInput): boolean {
  if (tab === "text") return input.text.trim().length === 0;
  if (tab === "document" || tab === "image") return input.file === null;
  return input.url.trim().length === 0;
}

// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { LibraryCard } from "../../api/types.ts";
import { BookViewer } from "./BookViewer.tsx";

const citations = [1, 2].map((id) => ({
  id, title: `Source ${id}`, url: `https://example${id}.org`, domain: `example${id}.org`, snippet: `Snippet ${id}`,
}));

const card: LibraryCard = {
  id: "1",
  call_number: "KAT-001",
  created_at: "2026-12-05T10:00:00Z",
  mode: "explain",
  source_type: "text",
  source_label: "Pasted text",
  title: "Photosynthesis",
  tags: [],
  summary: "1. **Light** – NADPH [1]. 2. **Calvin** – stroma [2]. <img src=x onerror=alert(1)>",
  explanation_sections: {
    mental_model: "A **factory** for sugar.",
    deep_dive: "Deep.",
    nuances_and_misconceptions: "Nuance.",
    curiosity_prompt: "Why?",
  },
  citations,
};

beforeEach(() => {
  Object.defineProperty(window, "innerWidth", { configurable: true, writable: true, value: 1280 });
  window.matchMedia = ((q: string) => ({ matches: q.includes("reduce"), media: q, addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia;
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

function open() {
  render(<BookViewer card={card} related={[]} onClose={vi.fn()} onOpenRelated={vi.fn()} />);
}

describe("BookViewer navigation", () => {
  it("has no bottom nav bar", () => {
    open();
    expect(document.querySelector(".book-nav")).toBeNull();
    expect(screen.queryByText(/Spread \d+ of \d+/, { selector: ".book-nav-count" })).toBeNull();
  });

  it("puts Previous on the left page and Next on the right page, with Previous disabled at the start", () => {
    open();
    const prev = screen.getByRole("button", { name: "Previous page" });
    const next = screen.getByRole("button", { name: "Next page" });
    expect(prev.closest(".book-page-left")).not.toBeNull();
    expect(next.closest(".book-page-right")).not.toBeNull();
    expect((prev as HTMLButtonElement).disabled).toBe(true);
    expect((next as HTMLButtonElement).disabled).toBe(false);
  });

  it("turns pages with the on-page buttons and arrow keys, and disables Next at the end", () => {
    open();
    const next = () => screen.getByRole("button", { name: "Next page" }) as HTMLButtonElement;
    const prev = () => screen.getByRole("button", { name: "Previous page" }) as HTMLButtonElement;
    fireEvent.click(next());
    expect(prev().disabled).toBe(false);
    fireEvent.keyDown(document, { key: "ArrowLeft" });
    expect(prev().disabled).toBe(true);
    for (let i = 0; i < 20 && !next().disabled; i++) fireEvent.keyDown(document, { key: "ArrowRight" });
    expect(next().disabled).toBe(true);
    expect(prev().disabled).toBe(false);
  });

  it("disables both controls while a page is turning", () => {
    vi.useFakeTimers();
    window.matchMedia = ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia;
    open();
    act(() => { vi.advanceTimersByTime(1000); });
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect((screen.getByRole("button", { name: "Next page" }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Previous page" }) as HTMLButtonElement).disabled).toBe(true);
    act(() => { vi.advanceTimersByTime(700); });
    expect((screen.getByRole("button", { name: "Previous page" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("puts both controls on the one page in the narrow layout", () => {
    window.innerWidth = 500;
    open();
    const page = screen.getByRole("button", { name: "Next page" }).closest(".book-page-single");
    expect(page).not.toBeNull();
    expect(within(page as HTMLElement).getByRole("button", { name: "Previous page" })).toBeTruthy();
  });
});

describe("BookViewer markdown", () => {
  it("renders the inline list as a list with working citation pills, and shows HTML as text", () => {
    open();
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    const items = document.querySelectorAll(".book-essence li");
    expect(items).toHaveLength(2);
    expect(items[0]?.querySelector("strong")?.textContent).toBe("Light");
    expect(items[0]?.querySelector("button")?.getAttribute("aria-label")).toBe("Source 1");
    expect(document.querySelector("img")).toBeNull();
  });
});

describe("BookViewer export", () => {
  it("downloads the card as a PDF", () => {
    const create = vi.fn(() => "blob:x");
    URL.createObjectURL = create;
    URL.revokeObjectURL = vi.fn();
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    open();
    fireEvent.click(screen.getByRole("button", { name: "Export as PDF" }));
    expect(create).toHaveBeenCalledTimes(1);
    expect(click).toHaveBeenCalledTimes(1);
  });
});

// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { LibraryCard } from "../../api/types.ts";
import { SpecimenSheet } from "./SpecimenSheet.tsx";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const citations = [1, 2, 3].map((id) => ({
  id,
  title: `Source ${id} title`,
  url: `https://example${id}.org/page`,
  domain: `example${id}.org`,
  snippet: `Snippet ${id}`,
}));

const explainCard: LibraryCard = {
  id: "1",
  call_number: "KAT-001",
  created_at: "2026-12-05T10:00:00Z",
  mode: "explain",
  source_type: "text",
  source_label: "Pasted text",
  title: "How tides work",
  tags: ["physics"],
  summary: "The moon pulls on the sea [1].",
  explanation_sections: {
    mental_model: "Think of a stretched rubber band [2].",
    deep_dive: "Gravity gradients create bulges.",
    nuances_and_misconceptions: "Tides are not caused by the sun alone.",
    curiosity_prompt: "Why are there two bulges?",
  },
  citations,
};

const verifyCard: LibraryCard = {
  ...explainCard,
  id: "2",
  call_number: "KAT-002",
  mode: "verify",
  explanation_sections: undefined,
  verification_report: {
    overall_verdict: "MOSTLY_ACCURATE",
    confidence_note: "Good evidence overall.",
    claims: [
      { claim: "Claim A", verdict: "VERIFIED", explanation: "Backed up.", citation_ids: [1] },
      { claim: "Claim B", verdict: "DISPUTED", explanation: "Debated [3].", citation_ids: [2, 3] },
    ],
    missing_context: "Nothing about neap tides.",
  },
};

function renderSheet(card: LibraryCard | null, overrides: Partial<Parameters<typeof SpecimenSheet>[0]> = {}) {
  const props = { card, related: [], onClose: vi.fn(), onOpenRelated: vi.fn(), ...overrides };
  render(<SpecimenSheet {...props} />);
  return props;
}

describe("SpecimenSheet", () => {
  it("renders nothing for a null card", () => {
    const { container } = render(
      <SpecimenSheet card={null} related={[]} onClose={vi.fn()} onOpenRelated={vi.fn()} />,
    );
    expect(container.firstChild).toBeNull();
  });

  it("renders the explain sections in a modal dialog and focuses it", () => {
    renderSheet(explainCard);
    const dialog = screen.getByRole("dialog");
    expect(dialog.getAttribute("aria-modal")).toBe("true");
    expect(document.activeElement).toBe(dialog);
    for (const name of ["Mental Model", "Deep Dive", "What Most People Miss", "Curiosity Thread"]) {
      expect(screen.getByRole("heading", { name })).toBeTruthy();
    }
    expect(screen.getByRole("heading", { name: "How tides work" })).toBeTruthy();
  });

  it("closes on Escape, backdrop click and the close button", () => {
    const props = renderSheet(explainCard);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(props.onClose).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByTestId("sheet-backdrop"));
    expect(props.onClose).toHaveBeenCalledTimes(2);
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(props.onClose).toHaveBeenCalledTimes(3);
  });

  it("returns focus to the previously focused element on close", () => {
    const opener = document.createElement("button");
    document.body.appendChild(opener);
    opener.focus();
    const props = { related: [], onClose: vi.fn(), onOpenRelated: vi.fn() };
    const { rerender } = render(<SpecimenSheet card={explainCard} {...props} />);
    expect(document.activeElement).not.toBe(opener);
    rerender(<SpecimenSheet card={null} {...props} />);
    expect(document.activeElement).toBe(opener);
    opener.remove();
  });

  it("scrolls to and briefly highlights the matching source when a pill is clicked", () => {
    vi.useFakeTimers();
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    renderSheet(explainCard);
    const source = document.getElementById("source-2");
    expect(source).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Source 2" }));
    expect(scrollIntoView).toHaveBeenCalledTimes(1);
    expect(scrollIntoView.mock.contexts[0]).toBe(source);
    expect(source?.classList.contains("sheet-source-highlight")).toBe(true);
    act(() => {
      vi.advanceTimersByTime(1600);
    });
    expect(source?.classList.contains("sheet-source-highlight")).toBe(false);
  });

  it("opens every source link in a new tab with noopener noreferrer", () => {
    renderSheet(explainCard);
    for (const source of citations) {
      const link = screen.getByRole("link", { name: source.title });
      expect(link.getAttribute("target")).toBe("_blank");
      expect(link.getAttribute("rel")).toBe("noopener noreferrer");
      expect(link.getAttribute("href")).toBe(source.url);
    }
  });

  it("renders the overall stamp and one stamp per claim for verify cards", () => {
    renderSheet(verifyCard);
    expect(screen.getAllByText("MOSTLY ACCURATE")).toHaveLength(1);
    expect(screen.getAllByText("VERIFIED")).toHaveLength(1);
    expect(screen.getAllByText("DISPUTED / NUANCED")).toHaveLength(1);
    expect(document.querySelectorAll(".archival-stamp")).toHaveLength(3);
    expect(screen.getByRole("heading", { name: "Claim Audit" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Missing Context" })).toBeTruthy();
    expect(screen.getByText("Good evidence overall.")).toBeTruthy();
  });

  it("lists related specimens and opens one on click", () => {
    const other = { ...explainCard, id: "9", call_number: "KAT-009", title: "Moon phases" };
    const props = renderSheet(explainCard, { related: [other] });
    expect(screen.getByText("KAT-009")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Moon phases/ }));
    expect(props.onOpenRelated).toHaveBeenCalledWith(other);
  });

  it("clamps a long source snippet and expands it with the toggle", () => {
    const longSnippet = "A long excerpt from the source. ".repeat(40);
    const card = {
      ...explainCard,
      citations: [{ ...citations[0], snippet: longSnippet }, citations[1]],
    };
    const { container } = render(
      <SpecimenSheet card={card} related={[]} onClose={vi.fn()} onOpenRelated={vi.fn()} />,
    );
    const snippet = container.querySelector("#source-1 .sheet-source-snippet");
    expect(snippet?.classList.contains("sheet-source-snippet-clamped")).toBe(true);
    expect(screen.getAllByRole("button", { name: "Show more" })).toHaveLength(1);

    fireEvent.click(screen.getByRole("button", { name: "Show more" }));
    expect(snippet?.classList.contains("sheet-source-snippet-clamped")).toBe(false);
    const toggle = screen.getByRole("button", { name: "Show less" });
    expect(toggle.getAttribute("aria-expanded")).toBe("true");

    fireEvent.click(toggle);
    expect(snippet?.classList.contains("sheet-source-snippet-clamped")).toBe(true);
    expect(screen.getByRole("button", { name: "Show more" })).toBeTruthy();
  });
});

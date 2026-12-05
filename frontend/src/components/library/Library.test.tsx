// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { LibraryCard, LibraryFilters } from "../../api/types.ts";
import { CardGrid } from "./CardGrid.tsx";
import { FilterBar } from "./FilterBar.tsx";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const makeCard = (id: string, title: string): LibraryCard => ({
  id,
  call_number: `KAT-00${id}`,
  created_at: "2026-12-05T10:00:00Z",
  mode: "explain",
  source_type: "text",
  source_label: "Pasted text",
  title,
  tags: [],
  summary: "A summary.",
  citations: [],
});

const filters: LibraryFilters = { mode: "verify", source: "all", q: "" };

describe("CardGrid", () => {
  it("renders the empty state", () => {
    render(<CardGrid cards={[]} onOpen={vi.fn()} />);
    expect(screen.getByText("The drawers are empty. File your first specimen.")).toBeTruthy();
  });

  it("gives only the newId card the entrance class", () => {
    render(
      <CardGrid cards={[makeCard("1", "Old card"), makeCard("2", "Fresh card")]} onOpen={vi.fn()} newId="2" />,
    );
    expect(screen.getByLabelText("Fresh card").className).toContain("card-enter");
    expect(screen.getByLabelText("Old card").className).not.toContain("card-enter");
  });

  it("opens a card on click", () => {
    const onOpen = vi.fn();
    const card = makeCard("1", "Old card");
    render(<CardGrid cards={[card]} onOpen={onOpen} />);
    fireEvent.click(screen.getByLabelText("Old card"));
    expect(onOpen).toHaveBeenCalledWith(card);
  });
});

describe("FilterBar", () => {
  it("calls onChange once, 300 ms after typing, keeping other fields", () => {
    vi.useFakeTimers();
    const onChange = vi.fn();
    render(<FilterBar filters={filters} onChange={onChange} />);
    const input = screen.getByLabelText("Search the catalog");
    fireEvent.change(input, { target: { value: "ti" } });
    act(() => {
      vi.advanceTimersByTime(200);
    });
    fireEvent.change(input, { target: { value: "tides" } });
    act(() => {
      vi.advanceTimersByTime(299);
    });
    expect(onChange).not.toHaveBeenCalled();
    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith({ mode: "verify", source: "all", q: "tides" });
  });

  it("calls onChange with the chosen source and marks the active chip", () => {
    const onChange = vi.fn();
    render(<FilterBar filters={{ ...filters, source: "pdf" }} onChange={onChange} />);
    expect(screen.getByRole("button", { name: "PDF" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByRole("button", { name: "All" }).getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(screen.getByRole("button", { name: "YouTube" }));
    expect(onChange).toHaveBeenCalledWith({ mode: "verify", source: "youtube", q: "" });
  });

  it("has an IMAGE pill that filters by the image source", () => {
    const onChange = vi.fn();
    render(<FilterBar filters={filters} onChange={onChange} />);
    fireEvent.click(screen.getByRole("button", { name: "IMAGE" }));
    expect(onChange).toHaveBeenCalledWith({ mode: "verify", source: "image", q: "" });
  });
});

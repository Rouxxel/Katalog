// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { LibraryCard } from "../../api/types.ts";
import { SpecimenCard } from "./SpecimenCard.tsx";

afterEach(cleanup);

const base: LibraryCard = {
  id: "1",
  call_number: "KAT-001",
  created_at: "2026-12-05T10:00:00Z",
  mode: "explain",
  source_type: "text",
  source_label: "Pasted text",
  title: "How tides work",
  tags: ["physics"],
  summary: "The moon pulls on the sea [1].",
  citations: [],
};

const verifyCard: LibraryCard = {
  ...base,
  id: "2",
  mode: "verify",
  title: "Moon claim",
  verification_report: {
    overall_verdict: "MOSTLY_ACCURATE",
    confidence_note: "",
    claims: [],
    missing_context: "",
  },
};

describe("SpecimenCard", () => {
  it("shows the stamp for a verify card", () => {
    render(<SpecimenCard card={verifyCard} onOpen={() => {}} />);
    expect(screen.getByText("MOSTLY ACCURATE")).toBeTruthy();
  });

  it("shows no stamp for an explain card", () => {
    const { container } = render(<SpecimenCard card={base} onOpen={() => {}} />);
    expect(container.querySelector(".archival-stamp")).toBeNull();
  });

  it("calls onOpen once when Enter is pressed", () => {
    const onOpen = vi.fn();
    render(<SpecimenCard card={base} onOpen={onOpen} />);
    fireEvent.keyDown(screen.getByRole("button", { name: "How tides work" }), { key: "Enter" });
    expect(onOpen).toHaveBeenCalledTimes(1);
    expect(onOpen).toHaveBeenCalledWith(base);
  });

  it("opens on Space and on click", () => {
    const onOpen = vi.fn();
    render(<SpecimenCard card={base} onOpen={onOpen} />);
    const card = screen.getByRole("button", { name: "How tides work" });
    fireEvent.keyDown(card, { key: " " });
    fireEvent.click(card);
    expect(onOpen).toHaveBeenCalledTimes(2);
  });

  it("plays the entrance animation only when new", () => {
    const { container, rerender } = render(<SpecimenCard card={base} onOpen={() => {}} isNew />);
    expect(container.querySelector(".card-enter")).not.toBeNull();
    rerender(<SpecimenCard card={base} onOpen={() => {}} />);
    expect(container.querySelector(".card-enter")).toBeNull();
  });

  it("drops the listen button and its empty footer when showAudio is false", () => {
    const { container } = render(<SpecimenCard card={base} onOpen={() => {}} showAudio={false} />);
    expect(screen.queryByRole("button", { name: "Listen to Archivist" })).toBeNull();
    expect(container.querySelector(".specimen-footer")).toBeNull();
  });
});

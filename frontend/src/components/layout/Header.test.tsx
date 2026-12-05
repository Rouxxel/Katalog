// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Header } from "./Header.tsx";

afterEach(cleanup);

describe("Header", () => {
  it("shows the plural specimen counter", () => {
    render(<Header count={14} activeMode="all" onModeChange={() => {}} />);
    expect(screen.getByText("14 SPECIMENS INDEXED")).toBeTruthy();
  });

  it("shows the singular specimen counter", () => {
    render(<Header count={1} activeMode="all" onModeChange={() => {}} />);
    expect(screen.getByText("1 SPECIMEN INDEXED")).toBeTruthy();
  });

  it("calls onModeChange for each tab", () => {
    const onModeChange = vi.fn();
    render(<Header count={3} activeMode="all" onModeChange={onModeChange} />);
    fireEvent.click(screen.getByRole("button", { name: "Explanations" }));
    fireEvent.click(screen.getByRole("button", { name: "Fact-Checks" }));
    fireEvent.click(screen.getByRole("button", { name: "All" }));
    expect(onModeChange.mock.calls.map((c) => c[0])).toEqual(["explain", "verify", "all"]);
  });

  it("marks only the active tab as pressed", () => {
    render(<Header count={3} activeMode="verify" onModeChange={() => {}} />);
    const pressed = (name: string) =>
      screen.getByRole("button", { name }).getAttribute("aria-pressed");
    expect(pressed("Fact-Checks")).toBe("true");
    expect(pressed("All")).toBe("false");
    expect(pressed("Explanations")).toBe("false");
  });
});

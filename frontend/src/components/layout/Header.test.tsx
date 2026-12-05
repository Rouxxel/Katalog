// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Header } from "./Header.tsx";

afterEach(cleanup);

describe("Header", () => {
  it("shows the plural specimen counter", () => {
    render(<Header count={14} />);
    expect(screen.getByText("14 SPECIMENS INDEXED")).toBeTruthy();
  });

  it("shows the singular specimen counter", () => {
    render(<Header count={1} />);
    expect(screen.getByText("1 SPECIMEN INDEXED")).toBeTruthy();
  });

  it("has no mode filter in the top bar", () => {
    render(<Header count={3} />);
    expect(screen.queryByRole("navigation")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
  });
});

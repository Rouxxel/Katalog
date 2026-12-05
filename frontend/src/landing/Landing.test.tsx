// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Header } from "../components/layout/Header.tsx";
import Landing, { LANDING_TITLE } from "./Landing.tsx";

afterEach(cleanup);

describe("Landing", () => {
  it("renders the hero heading once", () => {
    render(<Landing />);
    const h1 = screen.getAllByRole("heading", { level: 1 });
    expect(h1).toHaveLength(1);
    expect(h1[0].textContent).toBe("Check the claim before you share it.");
  });

  it("links every Open the catalogue call to action to /app", () => {
    render(<Landing />);
    const ctas = screen.getAllByRole("link", { name: "Open the catalogue" });
    expect(ctas.length).toBeGreaterThanOrEqual(3);
    for (const cta of ctas) expect(cta.getAttribute("href")).toBe("/app");
    expect(screen.getByRole("link", { name: "See how it works" }).getAttribute("href")).toBe("#how");
  });

  it("shows the four steps and five verdict stamps", () => {
    render(<Landing />);
    const how = screen.getByRole("heading", { name: /From a doubtful claim/ }).closest("section")!;
    expect(within(how).getAllByRole("listitem")).toHaveLength(4);
    for (const label of ["VERIFIED", "MOSTLY ACCURATE", "DISPUTED / NUANCED", "MISLEADING / FALSE", "UNVERIFIED"]) {
      expect(screen.getByText(label)).toBeTruthy();
    }
  });

  it("sets the document title and restores it on unmount", () => {
    document.title = "Katalog";
    const { unmount } = render(<Landing />);
    expect(document.title).toBe(LANDING_TITLE);
    unmount();
    expect(document.title).toBe("Katalog");
  });
});

describe("Header brand", () => {
  it("links back to the landing page", () => {
    render(<Header count={2} />);
    const brand = screen.getByRole("link", { name: "Katalog home" });
    expect(brand.getAttribute("href")).toBe("/");
    expect(within(brand).getByText("KATALOG")).toBeTruthy();
  });
});

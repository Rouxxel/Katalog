// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { StepEvent } from "../../api/types.ts";
import { IndexingProgress } from "./IndexingProgress.tsx";

afterEach(cleanup);

const ev = (index: number, key: string): StepEvent => ({ index, total: 4, key, label: key });

describe("IndexingProgress", () => {
  it("renders numbered archival steps with the current one marked", () => {
    const { container } = render(
      <IndexingProgress
        mode="explain"
        steps={[ev(0, "reading_source"), ev(1, "consulting_archives")]}
        error={null}
      />,
    );
    expect(screen.getByText("01.")).toBeTruthy();
    expect(screen.getByText(/Reading the source/)).toBeTruthy();
    expect(container.querySelector(".indexing-step-done")).not.toBeNull();
    expect(container.querySelector('[aria-current="step"]')?.textContent).toContain(
      "Consulting the archives",
    );
    expect(container.querySelector(".compass-spin")).not.toBeNull();
    expect(screen.getByRole("status").textContent).toBe("Step 2 of 4: Consulting the archives");
  });

  it("shows the first step as current before any event arrives", () => {
    const { container } = render(<IndexingProgress mode="verify" steps={[]} error={null} />);
    expect(container.querySelectorAll(".indexing-step")).toHaveLength(5);
    expect(container.querySelector('[aria-current="step"]')?.textContent).toContain(
      "Reading the source",
    );
  });

  it("renders the error and pauses the compass when error is set", () => {
    const { container } = render(
      <IndexingProgress mode="explain" steps={[ev(0, "reading_source")]} error="Source unreachable" />,
    );
    expect(screen.getByRole("alert").textContent).toContain("Source unreachable");
    const compass = container.querySelector(".indexing-compass");
    expect(compass?.classList.contains("compass-paused")).toBe(true);
    expect(compass?.classList.contains("compass-spin")).toBe(false);
    expect(container.querySelector(".indexing-step-failed")).not.toBeNull();
  });
});

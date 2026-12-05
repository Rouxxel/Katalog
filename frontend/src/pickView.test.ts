import { describe, expect, it } from "vitest";
import { pickView } from "./pickView.ts";

describe("pickView", () => {
  it("shows the landing page at the root", () => {
    expect(pickView("/")).toBe("landing");
    expect(pickView("")).toBe("landing");
  });

  it("shows the app at /app and any other path", () => {
    expect(pickView("/app")).toBe("app");
    expect(pickView("/app/")).toBe("app");
    expect(pickView("/anything-else")).toBe("app");
  });
});

// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import SidePanel from "./SidePanel";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

it("provides every input in the panel and keeps the catalogue off the network", async () => {
  vi.stubEnv("VITE_USE_MOCK_API", "false");
  const fetchMock = vi.fn().mockRejectedValue(new TypeError("offline"));
  vi.stubGlobal("fetch", fetchMock);
  render(<SidePanel />);
  expect(screen.getAllByRole("tab").map(tab => tab.textContent)).toEqual([
    "Text", "Web article", "YouTube", "Document", "Image",
  ]);
  expect(screen.queryByRole("heading", { name: /catalogue/i })).toBeNull();
  expect(fetchMock).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText("Text to catalog"), { target: { value: "How do solar cells work?" } });
  fireEvent.click(screen.getByRole("button", { name: /^Explain$/ }));
  await waitFor(() => expect(screen.getByText(/Could not reach the server/)).toBeTruthy());
  expect(fetchMock).toHaveBeenCalledTimes(1);
  expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/api\/process$/);
  expect((screen.getByLabelText("Text to catalog") as HTMLTextAreaElement).value).toBe("How do solar cells work?");
});

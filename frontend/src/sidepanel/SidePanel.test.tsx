// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import SidePanel from "./SidePanel";
import { MOCK_JOB_DURATION_MS, resetMockData } from "../api/mock";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.useRealTimers();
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
  const depth = screen.getByRole<HTMLSelectElement>("combobox", { name: "Research depth" });
  expect(depth.value).toBe("standard");
  fireEvent.change(depth, { target: { value: "scholarly" } });
  fireEvent.change(screen.getByLabelText("Text to catalog"), { target: { value: "How do solar cells work?" } });
  fireEvent.click(screen.getByRole("button", { name: /^Explain$/ }));
  await waitFor(() => expect(screen.getByText(/Could not reach the server/)).toBeTruthy());
  expect(fetchMock).toHaveBeenCalledTimes(1);
  expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/api\/process$/);
  expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toMatchObject({ research_depth: "scholarly" });
  expect((screen.getByLabelText("Text to catalog") as HTMLTextAreaElement).value).toBe("How do solar cells work?");
});

it("keeps the scholarly choice when a follow-up becomes a new draft in the panel", async () => {
  vi.useFakeTimers();
  vi.stubEnv("VITE_USE_MOCK_API", "true");
  vi.stubGlobal("EventSource", undefined);
  vi.stubGlobal("matchMedia", () => ({ matches: true }));
  vi.stubGlobal("innerWidth", 400);
  resetMockData();

  render(<SidePanel />);
  fireEvent.change(screen.getByLabelText("Text to catalog"), { target: { value: "How do solar cells work?" } });
  fireEvent.click(screen.getByRole("button", { name: /^Explain$/ }));
  await act(async () => {
    await vi.advanceTimersByTimeAsync(MOCK_JOB_DURATION_MS);
  });
  const dialog = within(screen.getByRole("dialog"));
  fireEvent.click(dialog.getByRole("button", { name: /Follow up/ }));
  fireEvent.change(dialog.getByRole("combobox", { name: "Research depth" }), { target: { value: "scholarly" } });
  fireEvent.change(dialog.getByLabelText("Ask a question about this book"), { target: { value: "Why are piano keys different colors?" } });
  await act(async () => {
    fireEvent.click(dialog.getByRole("button", { name: "Ask follow-up" }));
  });
  fireEvent.click(dialog.getByRole("button", { name: "Start a new book" }));
  await act(async () => {
    await vi.advanceTimersByTimeAsync(20);
  });
  const draft = screen.getByLabelText<HTMLTextAreaElement>("Text to catalog");
  expect(draft.value).toBe("Why are piano keys different colors?");
  expect(document.activeElement).toBe(draft);
  expect(screen.getByRole<HTMLSelectElement>("combobox", { name: "Research depth" }).value).toBe("scholarly");
  expect(screen.queryByRole("dialog")).toBeNull();
});

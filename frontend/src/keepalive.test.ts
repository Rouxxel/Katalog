// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { startBackendKeepalive } from "./keepalive";

describe("backend wake-up", () => {
  const fetchMock = vi.fn<typeof fetch>();
  let stop: (() => void) | undefined;

  beforeEach(() => {
    vi.useFakeTimers();
    vi.stubEnv("VITE_BACKEND_KEEPALIVE", "true");
    vi.stubEnv("VITE_USE_MOCK_API", "false");
    vi.stubEnv("VITE_API_BASE_URL", "https://example.test/");
    fetchMock.mockReset().mockResolvedValue(new Response());
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    stop?.();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    vi.useRealTimers();
  });

  it.each([["", "false"], ["false", "false"], ["true", "true"]])(
    "starts no requests for keepalive=%s and mock=%s", async (enabled, mock) => {
      vi.stubEnv("VITE_BACKEND_KEEPALIVE", enabled);
      vi.stubEnv("VITE_USE_MOCK_API", mock);
      stop = startBackendKeepalive();
      await vi.advanceTimersByTimeAsync(360_000);
      expect(fetchMock).not.toHaveBeenCalled();
    },
  );

  it("pings immediately and every three minutes, including after a network failure", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("offline"));
    stop = startBackendKeepalive();
    window.dispatchEvent(new Event("pageshow"));
    expect(fetchMock).toHaveBeenCalledExactlyOnceWith("https://example.test/health", expect.objectContaining({
      cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer",
    }));
    await vi.advanceTimersByTimeAsync(179_999);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("aborts a stalled request and retries on the next tick", async () => {
    fetchMock.mockImplementationOnce((_url, options) => new Promise((_resolve, reject) => {
      options?.signal?.addEventListener("abort", () => reject(new Error("aborted")));
    }));
    stop = startBackendKeepalive();
    await vi.advanceTimersByTimeAsync(120_000);
    expect(fetchMock.mock.calls[0][1]?.signal?.aborted).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("stops on page exit, resumes on restore, and removes listeners on teardown", async () => {
    stop = startBackendKeepalive();
    window.dispatchEvent(new Event("pagehide"));
    expect(fetchMock.mock.calls[0][1]?.signal?.aborted).toBe(true);
    await vi.advanceTimersByTimeAsync(360_000);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    window.dispatchEvent(new Event("pageshow"));
    expect(fetchMock).toHaveBeenCalledTimes(2);
    stop();
    window.dispatchEvent(new Event("pageshow"));
    await vi.advanceTimersByTimeAsync(360_000);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});

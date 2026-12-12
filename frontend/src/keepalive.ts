import { apiUrl, isMockMode } from "./api/config";

const INTERVAL_MS = 180_000;
const REQUEST_TIMEOUT_MS = 120_000;

/** Start the website's optional wake-up loop and return its teardown. */
export function startBackendKeepalive(): () => void {
  if (import.meta.env.VITE_BACKEND_KEEPALIVE !== "true" || isMockMode()) return () => {};

  let interval: number | undefined;
  let pending: AbortController | undefined;

  async function ping() {
    if (pending) return;
    const request = new AbortController();
    pending = request;
    const timeout = window.setTimeout(() => request.abort(), REQUEST_TIMEOUT_MS);
    try {
      await fetch(apiUrl("/health"), {
        cache: "no-store",
        credentials: "omit",
        referrerPolicy: "no-referrer",
        signal: request.signal,
      });
    } catch {
      // Best effort during cold starts and offline periods. The next tick retries.
    } finally {
      window.clearTimeout(timeout);
      if (pending === request) pending = undefined;
    }
  }

  function start() {
    if (interval !== undefined) return;
    interval = window.setInterval(ping, INTERVAL_MS);
    void ping();
  }

  function pause() {
    window.clearInterval(interval);
    interval = undefined;
    pending?.abort();
    pending = undefined;
  }

  start();
  window.addEventListener("pagehide", pause);
  // A page restored from the back/forward cache does not rerun main.tsx.
  window.addEventListener("pageshow", start);
  return () => {
    pause();
    window.removeEventListener("pagehide", pause);
    window.removeEventListener("pageshow", start);
  };
}

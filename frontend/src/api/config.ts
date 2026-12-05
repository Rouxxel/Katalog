// Deployment settings for the API layer, read from Vite env variables at call time.

/** Base address of the backend with any trailing slashes removed, or "" for same origin. */
export function apiBaseUrl(): string {
  const raw: unknown = import.meta.env.VITE_API_BASE_URL;
  if (typeof raw !== "string") return "";
  return raw.trim().replace(/\/+$/, "");
}

/** Prefixes a root-relative path such as "/api/library" with the configured base address. */
export function apiUrl(path: string): string {
  return `${apiBaseUrl()}${path}`;
}

/**
 * Resolves an audio address from the API. Root-relative paths ("/static/audio/...")
 * get the configured base address. Absolute and blob addresses pass through unchanged.
 */
export function audioUrl(url: string): string {
  return url.startsWith("/") && !url.startsWith("//") ? apiUrl(url) : url;
}

/** True when the app should serve sample data instead of calling a backend. */
export function isMockMode(): boolean {
  return import.meta.env.VITE_USE_MOCK_API === "true";
}

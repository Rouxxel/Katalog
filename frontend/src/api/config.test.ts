import { afterEach, describe, expect, it, vi } from "vitest";
import { apiBaseUrl, apiUrl, audioUrl, isMockMode } from "./config";

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("apiUrl", () => {
  it("is a no-op when no base address is set", () => {
    vi.stubEnv("VITE_API_BASE_URL", "");
    expect(apiBaseUrl()).toBe("");
    expect(apiUrl("/api/library")).toBe("/api/library");
  });

  it("prefixes the base address and drops trailing slashes", () => {
    vi.stubEnv("VITE_API_BASE_URL", " https://api.katalog.app/// ");
    expect(apiUrl("/api/library")).toBe("https://api.katalog.app/api/library");
  });
});

describe("audioUrl", () => {
  it("leaves paths unchanged when no base address is set", () => {
    vi.stubEnv("VITE_API_BASE_URL", "");
    expect(audioUrl("/static/audio/a.mp3")).toBe("/static/audio/a.mp3");
  });

  it("prefixes root-relative paths only", () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://api.katalog.app");
    expect(audioUrl("/static/audio/a.mp3")).toBe("https://api.katalog.app/static/audio/a.mp3");
    expect(audioUrl("https://cdn.test/a.mp3")).toBe("https://cdn.test/a.mp3");
    expect(audioUrl("blob:abc")).toBe("blob:abc");
  });
});

describe("isMockMode", () => {
  it("is true only for the value true", () => {
    vi.stubEnv("VITE_USE_MOCK_API", "true");
    expect(isMockMode()).toBe(true);
    vi.stubEnv("VITE_USE_MOCK_API", "false");
    expect(isMockMode()).toBe(false);
    vi.stubEnv("VITE_USE_MOCK_API", "");
    expect(isMockMode()).toBe(false);
  });
});

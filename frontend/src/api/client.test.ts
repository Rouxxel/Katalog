import { afterEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  getHealth,
  jobEventsUrl,
  listLibrary,
  narrateCard,
  startFollowup,
  startJob,
  transcribeAudio,
} from "./client";

function mockFetch(body: unknown, status = 200) {
  const fn = vi.fn().mockResolvedValue(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
  vi.stubGlobal("fetch", fn);
  return fn;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("startJob", () => {
  it("posts JSON for text input and returns the job id", async () => {
    const fetchMock = mockFetch({ job_id: "j1" }, 202);
    const id = await startJob({ kind: "json", mode: "explain", source_type: "text", content: "hello" });
    expect(id).toBe("j1");
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/process");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({
      mode: "explain",
      source_type: "text",
      content: "hello",
    });
  });

  it("includes research depth and the note in the JSON body", async () => {
    const fetchMock = mockFetch({ job_id: "j3" }, 202);
    await startJob({ kind: "json", mode: "verify", source_type: "url", content: "https://a.org/x", note: "Is it true?", research_depth: "scholarly" });
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(JSON.parse(init.body as string)).toEqual({
      mode: "verify",
      source_type: "url",
      content: "https://a.org/x",
      note: "Is it true?",
      research_depth: "scholarly",
    });
  });

  it("sends the note as a form field for a file and leaves it out when absent", async () => {
    const file = new File(["x"], "paper.pdf");
    let fetchMock = mockFetch({ job_id: "j4" }, 202);
    await startJob({ kind: "file", mode: "explain", file, note: "Chapter 2" });
    const withNote = (fetchMock.mock.calls[0] as [string, RequestInit])[1].body as FormData;
    fetchMock = mockFetch({ job_id: "j5" }, 202);
    await startJob({ kind: "file", mode: "explain", file });
    const without = (fetchMock.mock.calls[0] as [string, RequestInit])[1].body as FormData;
    expect(withNote.get("note")).toBe("Chapter 2");
    expect(without.has("note")).toBe(false);
  });

  it("posts FormData for a file", async () => {
    const fetchMock = mockFetch({ job_id: "j2" }, 202);
    const file = new File(["x"], "paper.pdf", { type: "application/pdf" });
    const id = await startJob({ kind: "file", mode: "verify", file, research_depth: "scholarly" });
    expect(id).toBe("j2");
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/process-file");
    const form = init.body as FormData;
    expect(form).toBeInstanceOf(FormData);
    expect((form.get("file") as File).name).toBe("paper.pdf");
    expect(form.get("mode")).toBe("verify");
    expect(form.get("research_depth")).toBe("scholarly");
  });

  it("surfaces the server detail for a 415", async () => {
    mockFetch({ detail: "Unsupported file type: .doc" }, 415);
    const file = new File(["x"], "old.doc");
    const err = await startJob({ kind: "file", mode: "explain", file }).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).message).toBe("Unsupported file type: .doc");
    expect((err as ApiError).status).toBe(415);
  });

  it("falls back to a generic message when the body has no detail", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("oops", { status: 500 })));
    await expect(
      startJob({ kind: "json", mode: "explain", source_type: "text", content: "x" }),
    ).rejects.toThrow("Request failed (500)");
  });
});

describe("listLibrary", () => {
  it("omits 'all' filters and empty q", async () => {
    const fetchMock = mockFetch([]);
    await listLibrary({ mode: "all", source: "all", q: "  " });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/library");
  });

  it("includes active filters", async () => {
    const fetchMock = mockFetch([]);
    await listLibrary({ mode: "verify", source: "pdf", q: "black holes" });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/library?mode=verify&source_type=pdf&q=black+holes");
  });
});

describe("other calls", () => {
  it("sends scholarly research and the selected context on follow-up", async () => {
    const fetchMock = mockFetch({ job_id: "follow" }, 202);
    const input = { question: "How was it measured?", mode: "explain", context_card_id: "child", research_depth: "scholarly" } as const;
    await expect(startFollowup("root", input)).resolves.toEqual({ job_id: "follow" });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/library/root/followups");
    expect(JSON.parse(init.body as string)).toEqual(input);
  });

  it("narrateCard posts to the narrate endpoint", async () => {
    const fetchMock = mockFetch({ audio_url: "/static/audio/c1.mp3" });
    const res = await narrateCard("c1");
    expect(res.audio_url).toBe("/static/audio/c1.mp3");
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/library/c1/narrate");
    expect(init.method).toBe("POST");
  });

  it("transcribeAudio sends the blob as 'audio'", async () => {
    const fetchMock = mockFetch({ transcript: "hi" });
    const res = await transcribeAudio(new Blob(["a"], { type: "audio/webm" }));
    expect(res.transcript).toBe("hi");
    const form = (fetchMock.mock.calls[0] as [string, RequestInit])[1].body as FormData;
    expect(form.get("audio")).toBeInstanceOf(Blob);
  });

  it("getHealth reports a network failure readably", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fetch failed")));
    await expect(getHealth()).rejects.toThrow(/Could not reach the server/);
  });
});

describe("base address", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("prefixes JSON calls", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://api.katalog.app/");
    const fetchMock = mockFetch([]);
    await listLibrary({ mode: "all", source: "all", q: "" });
    expect(fetchMock.mock.calls[0][0]).toBe("https://api.katalog.app/api/library");
  });

  it("prefixes multipart calls", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://api.katalog.app");
    const fetchMock = mockFetch({ job_id: "j" }, 202);
    await startJob({ kind: "file", mode: "explain", file: new File(["x"], "a.pdf") });
    expect(fetchMock.mock.calls[0][0]).toBe("https://api.katalog.app/api/process-file");
    mockFetch({ transcript: "hi" });
    const second = mockFetch({ transcript: "hi" });
    await transcribeAudio(new Blob(["x"]));
    expect(second.mock.calls[0][0]).toBe("https://api.katalog.app/api/transcribe");
  });

  it("prefixes the events URL", () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://api.katalog.app");
    expect(jobEventsUrl("j 1")).toBe("https://api.katalog.app/api/jobs/j%201/events");
  });

  it("leaves URLs relative when unset", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "");
    expect(jobEventsUrl("j1")).toBe("/api/jobs/j1/events");
    const fetchMock = mockFetch({ status: "ok" });
    await getHealth();
    expect(fetchMock.mock.calls[0][0]).toBe("/api/health");
  });
});

describe("mock mode", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("makes no network calls and reports narration as unavailable", async () => {
    vi.stubEnv("VITE_USE_MOCK_API", "true");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    expect(await listLibrary({ mode: "all", source: "all", q: "" })).toHaveLength(4);
    expect((await getHealth()).library_count).toBe(4);
    await expect(narrateCard("x")).rejects.toThrow("Not available in mock mode");
    await expect(transcribeAudio(new Blob(["x"]))).rejects.toThrow("Not available in mock mode");
    const id = await startJob({ kind: "json", mode: "verify", source_type: "text", content: "claim" });
    expect(jobEventsUrl(id)).toBe(`mock://jobs/${id}/events`);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

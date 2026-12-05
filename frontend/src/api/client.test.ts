import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, getHealth, listLibrary, narrateCard, startJob, transcribeAudio } from "./client";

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

  it("posts FormData for a file", async () => {
    const fetchMock = mockFetch({ job_id: "j2" }, 202);
    const file = new File(["x"], "paper.pdf", { type: "application/pdf" });
    const id = await startJob({ kind: "file", mode: "verify", file });
    expect(id).toBe("j2");
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/process-file");
    const form = init.body as FormData;
    expect(form).toBeInstanceOf(FormData);
    expect((form.get("file") as File).name).toBe("paper.pdf");
    expect(form.get("mode")).toBe("verify");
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

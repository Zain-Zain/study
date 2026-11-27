import { afterEach, describe, expect, it, vi } from "vitest";
import { apiFetch, apiStream, ApiError } from "./api";

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

afterEach(() => vi.restoreAllMocks());

describe("apiFetch", () => {
  it("returns parsed JSON on success", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json(200, { status: "ok" }));
    await expect(apiFetch("/health")).resolves.toEqual({ status: "ok" });
    expect(fetch).toHaveBeenCalledWith("/api/health", expect.anything());
  });
  it("throws ApiError with server code and message", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      json(409, { error: { code: "subject_exists", message: "Already exists." } }));
    await expect(apiFetch("/subjects", { method: "POST" })).rejects.toMatchObject(
      { status: 409, code: "subject_exists", message: "Already exists." });
  });
  it("maps a failed fetch to network_error", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    const err = await apiFetch("/health").catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 0, code: "network_error" });
  });
  it("maps a proxy 502 with a non-JSON body to network_error", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("Bad Gateway", { status: 502 }));
    await expect(apiFetch("/health")).rejects.toMatchObject({ code: "network_error" });
  });
  it("returns undefined for 204", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
    await expect(apiFetch("/subjects/1", { method: "DELETE" })).resolves.toBeUndefined();
  });
  it("rethrows aborts instead of reporting a network error", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new DOMException("Aborted", "AbortError"));
    const err = await apiFetch("/health").catch((e) => e);
    expect(err).not.toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ name: "AbortError" });
  });
  it("throws invalid_response for a 200 with a non-JSON body", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("<html>", { status: 200 }));
    await expect(apiFetch("/health")).rejects.toMatchObject({ status: 200, code: "invalid_response" });
  });
  it("exposes validation fields on ApiError", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      json(422, { error: { code: "validation_error", message: "bad", fields: { name: "Too long" } } }));
    const err = (await apiFetch("/subjects", { method: "POST" }).catch((e) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.fields).toEqual({ name: "Too long" });
  });
  it("does not set Content-Type on a FormData body", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(json(200, {}));
    await apiFetch("/upload", { method: "POST", body: new FormData() });
    const headers = spy.mock.calls[0][1]!.headers as Headers;
    expect(headers.has("Content-Type")).toBe(false);
  });
  it("sends application/json for a string body", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(json(200, {}));
    await apiFetch("/subjects", { method: "POST", body: "{}" });
    expect((spy.mock.calls[0][1]!.headers as Headers).get("Content-Type")).toBe("application/json");
  });
  it("keeps a caller-provided Accept", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(json(200, {}));
    await apiFetch("/x", { headers: { Accept: "text/event-stream" } });
    expect((spy.mock.calls[0][1]!.headers as Headers).get("Accept")).toBe("text/event-stream");
  });
});

describe("apiStream", () => {
  const sse = (chunks: string[], status = 200) =>
    new Response(
      new ReadableStream({
        start(c) {
          for (const x of chunks) c.enqueue(new TextEncoder().encode(x));
          c.close();
        },
      }),
      { status, headers: { "Content-Type": "text/event-stream" } },
    );

  it("yields events even when split across chunks", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      sse(['event: delta\ndata: {"te', 'xt":"hi"}\n\nevent: done\ndata: {"a":1}\n\n']),
    );
    const out = [];
    for await (const e of apiStream("/x", {})) out.push(e);
    expect(out).toEqual([
      { event: "delta", data: { text: "hi" } },
      { event: "done", data: { a: 1 } },
    ]);
  });
  it("throws the JSON error before the stream starts", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json(402, { error: { code: "budget_reached", message: "No budget." } }));
    await expect(apiStream("/x", {}).next()).rejects.toMatchObject({ status: 402, code: "budget_reached" });
  });
});

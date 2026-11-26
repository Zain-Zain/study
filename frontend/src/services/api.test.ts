import { afterEach, describe, expect, it, vi } from "vitest";
import { apiFetch, ApiError } from "./api";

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
});

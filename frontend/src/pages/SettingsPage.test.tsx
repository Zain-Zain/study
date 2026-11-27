import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import SettingsPage from "./SettingsPage";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("SettingsPage", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url === "/api/health")
          return json(200, { status: "ok", database: "ok", ai: { configured: true, model: "claude-haiku-5-5" } });
        if (url === "/api/ai/status")
          return json(200, {
            configured: true,
            model: "claude-haiku-5-5",
            monthly_cap_usd: "5.0",
            spent_usd: "0.018000",
            remaining_usd: "4.982",
          });
        throw new Error(`unexpected ${url}`);
      }),
    );
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows the key status, model and monthly budget with a link to Usage", async () => {
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <SettingsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText("Configured")).toBeInTheDocument();
    expect(screen.getByText("claude-haiku-5-5")).toBeInTheDocument();
    expect(await screen.findByText("$0.018 of $5.00 used")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View usage" })).toHaveAttribute("href", "/usage");
  });
});

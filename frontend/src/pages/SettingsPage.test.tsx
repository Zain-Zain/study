import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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
      vi.fn(async (url: string, init?: RequestInit) => {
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
        if (url === "/api/settings/study" && init?.method === "PATCH") {
          const n = JSON.parse(init.body as string).new_cards_per_day;
          return n > 200
            ? json(422, { error: { code: "validation_error", message: "Invalid", fields: { new_cards_per_day: "Must be 200 or less." } } })
            : json(200, { new_cards_per_day: n });
        }
        if (url === "/api/settings/study") return json(200, { new_cards_per_day: 20 });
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

  it("saves new cards per day and shows a validation error", async () => {
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <SettingsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    const input = await screen.findByLabelText("New cards per day");
    await screen.findByDisplayValue("20");
    await user.clear(input);
    await user.type(input, "300");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Use a whole number from 0 to 200.");
    expect(input).toHaveAttribute("aria-invalid", "true");
    await user.clear(input);
    await user.type(input, "15");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(input).toHaveValue(15);
  });

  it("shows an error notice when the save fails without a field error", async () => {
    const user = userEvent.setup();
    const base = fetch as unknown as (u: string, i?: RequestInit) => Promise<Response>;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (init?.method === "PATCH") throw new TypeError("Failed to fetch");
        return base(url, init);
      }),
    );
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter>
          <SettingsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await screen.findByDisplayValue("20");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByText("Saved.")).not.toBeInTheDocument();
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import UsagePage from "./UsagePage";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const usage = (month: string, over: Record<string, unknown> = {}) => ({
  month,
  totals: {
    calls: 3,
    input_tokens: 4200,
    output_tokens: 900,
    cache_creation_input_tokens: 0,
    cache_read_input_tokens: 120,
    cost_usd: "0.018000",
  },
  by_operation: [{ operation: "slide_vision", calls: 3, input_tokens: 4200, output_tokens: 900, cost_usd: "0.018000" }],
  by_day: [{ date: `${month}-03`, calls: 3, cost_usd: "0.018000" }],
  budget: { app_cap_usd: "5.0", app_spent_usd: "0.018000", user_cap_usd: null, user_spent_usd: "0.018000" },
  ...over,
});

const empty = (month: string) =>
  usage(month, {
    totals: {
      calls: 0,
      input_tokens: 0,
      output_tokens: 0,
      cache_creation_input_tokens: 0,
      cache_read_input_tokens: 0,
      cost_usd: "0",
    },
    by_operation: [],
    by_day: [],
    budget: { app_cap_usd: "5.0", app_spent_usd: "0", user_cap_usd: null, user_spent_usd: "0" },
  });

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <UsagePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const currentMonth = () => new Date().toISOString().slice(0, 7);

describe("UsagePage", () => {
  const fetchMock = vi.fn();
  let respond: (month: string) => unknown;

  beforeEach(() => {
    respond = usage;
    fetchMock.mockReset();
    fetchMock.mockImplementation(async (url: string) => {
      const month = new URL(url, "http://x").searchParams.get("month");
      if (url.startsWith("/api/usage")) return json(200, respond(month ?? currentMonth()));
      throw new Error(`unexpected ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows the budget, totals and tables", async () => {
    renderPage();
    expect(await screen.findByText("Spent £0.013 of £3.75 this month")).toBeInTheDocument();
    const meter = screen.getByRole("meter");
    expect(meter).toHaveAttribute("aria-valuemin", "0");
    expect(meter).toHaveAttribute("aria-valuemax", "5");
    expect(meter).toHaveAttribute("aria-valuenow", "0.018");
    expect(meter).toHaveAttribute("aria-valuetext", "£0.013 of £3.75 used");

    const totals = screen.getByText("Cache writes").closest("dl")!;
    expect(within(totals).getByText("Calls", { selector: "dt" }).nextElementSibling).toHaveTextContent("3");
    expect(within(totals).getByText("Input tokens").nextElementSibling).toHaveTextContent("4,200");

    const byOp = screen.getByRole("table", { name: "By operation" });
    expect(within(byOp).getByText("Slide reading")).toBeInTheDocument();
    expect(within(byOp).getByRole("cell", { name: "£0.013" })).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "By day" })).toBeInTheDocument();
  });

  it("labels the generation operations", async () => {
    const row = (operation: string) => ({ operation, calls: 1, input_tokens: 10, output_tokens: 5, cost_usd: "0.001" });
    respond = (month) =>
      usage(month, { by_operation: [row("generate_cards"), row("generate_quiz"), row("generate_summary")] });
    renderPage();
    const byOp = await screen.findByRole("table", { name: "By operation" });
    expect(within(byOp).getByText("Card generation")).toBeInTheDocument();
    expect(within(byOp).getByText("Quiz generation")).toBeInTheDocument();
    expect(within(byOp).getByText("Summary")).toBeInTheDocument();
  });

  it("shows an empty state", async () => {
    respond = empty;
    renderPage();
    const label = new Date().toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "UTC" });
    expect(await screen.findByText(`No AI calls in ${label}.`)).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("disables next at the current month and steps back a month", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("meter");
    expect(screen.getByRole("button", { name: "Next month" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Previous month" }));
    await screen.findByRole("meter");
    expect(fetchMock.mock.calls.some(([url]) => /month=\d{4}-\d{2}/.test(url))).toBe(true);
    expect(screen.getByRole("button", { name: "Next month" })).toBeEnabled();
  });

  it("names the month instead of saying this month for a past month", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText(/this month$/);
    await user.click(screen.getByRole("button", { name: "Previous month" }));
    const now = new Date();
    const prev = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() - 1, 1));
    const label = prev.toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "UTC" });
    expect(await screen.findByText(`Spent £0.013 of £3.75 in ${label}`)).toBeInTheDocument();
    expect(screen.queryByText(/this month/)).not.toBeInTheDocument();
  });
});

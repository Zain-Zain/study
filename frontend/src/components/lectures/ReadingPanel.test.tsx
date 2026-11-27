import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ReadingPanel } from "./ReadingPanel";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const reading = (over: Record<string, unknown> = {}) => ({
  configured: true,
  flagged: 5,
  read: 2,
  unread: 3,
  estimated_cost_usd: "0.002100",
  worst_case_cost_usd: "0.009000",
  budget: { cap_usd: "5.0", spent_usd: "0.5", remaining_usd: "4.5" },
  job: null,
  ...over,
});

const job = (status: string, done = 1, total = 3, error: string | null = null) => ({
  status,
  progress: { done, total },
  error,
});

let lastClient: QueryClient;

function renderPanel() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  lastClient = client;
  return render(
    <QueryClientProvider client={client}>
      <ReadingPanel lectureId={7} />
    </QueryClientProvider>,
  );
}

describe("ReadingPanel", () => {
  const fetchMock = vi.fn();
  let state: ReturnType<typeof reading>;
  let postResponse: () => Response;

  beforeEach(() => {
    state = reading();
    postResponse = () => json(202, reading({ job: job("queued", 0, 3) }));
    fetchMock.mockReset();
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
      if (url === "/api/lectures/7/reading" && init?.method === "POST") return postResponse();
      if (url === "/api/lectures/7/reading") return json(200, state);
      throw new Error(`unexpected ${init?.method ?? "GET"} ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders nothing when no slides are flagged and there is no job", async () => {
    state = reading({ flagged: 0, read: 0, unread: 0 });
    const { container } = renderPanel();
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
    await new Promise((r) => setTimeout(r, 20));
    expect(container.querySelector("section")).toBeNull();
  });

  it("explains how to add an API key when not configured", async () => {
    state = reading({ configured: false });
    renderPanel();
    expect(
      await screen.findByText(
        "Reading image slides needs an Anthropic API key. Add ANTHROPIC_API_KEY to backend/.env and restart the backend.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Read \d+ slides/ })).not.toBeInTheDocument();
  });

  it("offers to read unread slides with an estimate", async () => {
    renderPanel();
    expect(
      await screen.findByText("3 slides are mostly images. Claude can read them for about $0.0021."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Read 3 slides" })).toBeInTheDocument();
  });

  it("confirms before posting, then shows progress", async () => {
    const user = userEvent.setup();
    renderPanel();
    await user.click(await screen.findByRole("button", { name: "Read 3 slides" }));
    expect(
      screen.getByText("Read 3 slides for about $0.0021? You have $4.50 of $5.00 left this month."),
    ).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(false);

    state = reading({ job: job("running", 1, 3) });
    await user.click(screen.getByRole("button", { name: "Confirm" }));
    const bar = await screen.findByRole("progressbar");
    expect(bar).toHaveAttribute("aria-valuenow", "0");
    expect(bar).toHaveAttribute("aria-valuemax", "3");
    expect(screen.getByText("Reading slide 0 of 3")).toBeInTheDocument();
    expect(fetchMock.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(1);
  });

  it("shows progress and announces it politely", async () => {
    state = reading({ job: job("running", 2, 3) });
    renderPanel();
    expect(await screen.findByText("Reading slide 2 of 3")).toBeInTheDocument();
    expect(screen.getByText("Reading slide 2 of 3").closest("[aria-live='polite']")).not.toBeNull();
  });

  it("shows a failed job's error and offers to resume", async () => {
    state = reading({ job: job("failed", 1, 3, "Claude is unavailable right now. Try again in a few minutes.") });
    renderPanel();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Claude is unavailable right now. Try again in a few minutes.",
    );
    expect(screen.getByRole("button", { name: "Read 3 slides" })).toBeInTheDocument();
  });

  it("says when everything has been read", async () => {
    state = reading({ read: 5, unread: 0, job: job("done", 3, 3) });
    renderPanel();
    expect(await screen.findByText("All 5 image slides have been read by Claude.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Read/ })).not.toBeInTheDocument();
  });

  it("shows API errors such as a used-up budget inline", async () => {
    postResponse = () =>
      json(402, {
        error: { code: "budget_reached", message: "This month's AI budget of $5.00 is used up. It resets on the 1st." },
      });
    const user = userEvent.setup();
    renderPanel();
    await user.click(await screen.findByRole("button", { name: "Read 3 slides" }));
    await user.click(screen.getByRole("button", { name: "Confirm" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This month's AI budget of $5.00 is used up.");
    expect(screen.getByRole("button", { name: "Read 3 slides" })).toBeInTheDocument();
  });

  it("Escape cancels the confirm and returns focus to the button", async () => {
    const user = userEvent.setup();
    renderPanel();
    await user.click(await screen.findByRole("button", { name: "Read 3 slides" }));
    expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("button", { name: "Confirm" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Read 3 slides" })).toHaveFocus();
  });

  it("Cancel returns focus to the button", async () => {
    const user = userEvent.setup();
    renderPanel();
    await user.click(await screen.findByRole("button", { name: "Read 3 slides" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("button", { name: "Read 3 slides" })).toHaveFocus();
  });

  it("disables reading and says why when the worst case is more than what's left", async () => {
    state = reading({
      worst_case_cost_usd: "0.600000",
      budget: { cap_usd: "5.0", spent_usd: "4.5", remaining_usd: "0.5" },
    });
    renderPanel();
    expect(await screen.findByRole("button", { name: "Read 3 slides" })).toBeDisabled();
    expect(
      screen.getByText("Reading these slides could cost up to $0.60, more than the $0.50 left this month."),
    ).toBeInTheDocument();
  });

  it("keeps reading enabled when the worst case fits", async () => {
    renderPanel();
    expect(await screen.findByRole("button", { name: "Read 3 slides" })).toBeEnabled();
    expect(screen.queryByText(/could cost up to/)).not.toBeInTheDocument();
  });

  it("moves focus to the status region after Confirm", async () => {
    const user = userEvent.setup();
    renderPanel();
    await user.click(await screen.findByRole("button", { name: "Read 3 slides" }));
    state = reading({ job: job("running", 1, 3) });
    await user.click(screen.getByRole("button", { name: "Confirm" }));
    await screen.findByRole("progressbar");
    const region = document.querySelector("[aria-live='polite']");
    expect(region).toHaveFocus();
    expect(region).toHaveAttribute("tabindex", "-1");
  });

  it("refreshes the generate estimates when the reading job finishes", async () => {
    state = reading({ job: job("running", 1, 3) });
    renderPanel();
    await screen.findByText(/Reading/);
    const spy = vi.spyOn(lastClient, "invalidateQueries");
    state = reading({ read: 5, unread: 0, job: job("done", 3, 3) });
    await lastClient.invalidateQueries({ queryKey: ["reading", 7] });
    await vi.waitFor(() =>
      expect(spy.mock.calls.some(([filters]) => JSON.stringify(filters?.queryKey) === '["generate",7]')).toBe(true),
    );
  });
});

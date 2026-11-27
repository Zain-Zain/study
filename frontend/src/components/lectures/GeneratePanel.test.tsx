import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GeneratePanel } from "./GeneratePanel";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

type Job = { status: string; progress: { done: number; total: number }; error: string | null; result: unknown };
const job = (status: string, over: Partial<Job> = {}): Job => ({
  status,
  progress: { done: 1, total: 4 },
  error: null,
  result: null,
  ...over,
});

const estimate = (over: Record<string, unknown> = {}) => ({
  groups: 4,
  cached_groups: 0,
  estimated_cost_usd: "0.04",
  worst_case_cost_usd: "0.2",
  budget: { cap_usd: "5.0", spent_usd: "0.5", remaining_usd: "4.5" },
  job: null,
  ...over,
});

const reading: { job: Job | null; [key: string]: unknown } = {
  configured: true,
  flagged: 0,
  read: 0,
  unread: 0,
  estimated_cost_usd: "0",
  worst_case_cost_usd: "0",
  budget: { cap_usd: "5.0", spent_usd: "0", remaining_usd: "5.0" },
  job: null,
};

describe("GeneratePanel", () => {
  const fetchMock = vi.fn();
  let configured: boolean;
  let decks: { id: number; name: string }[];
  let est: Record<"cards" | "quiz" | "summary", Record<string, unknown>>;
  let readingState: typeof reading;
  let postError: Response | null;

  const posts = () => fetchMock.mock.calls.filter(([, init]) => init?.method === "POST");

  beforeEach(() => {
    configured = true;
    decks = [];
    est = { cards: estimate(), quiz: estimate(), summary: estimate() };
    readingState = reading;
    postError = null;
    fetchMock.mockReset();
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
      if (url === "/api/ai/status")
        return json(200, { configured, model: "m", monthly_cap_usd: "5", spent_usd: "0", remaining_usd: "5" });
      if (url === "/api/lectures/7/reading") return json(200, readingState);
      if (url === "/api/subjects/1/decks") return json(200, decks.map((d) => ({ ...d, subject_id: 1, counts: {} })));
      const m = /^\/api\/lectures\/7\/generate\/(cards|quiz|summary)/.exec(url);
      if (m) {
        const kind = m[1] as "cards" | "quiz" | "summary";
        if (init?.method === "POST") {
          if (postError) return postError;
          est[kind] = { ...est[kind], job: job("queued", { progress: { done: 0, total: 4 } }) };
        }
        return json(init?.method === "POST" ? 202 : 200, est[kind]);
      }
      throw new Error(`unexpected ${init?.method ?? "GET"} ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => vi.unstubAllGlobals());

  function renderPanel(hasSummary = false) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    return render(
      <QueryClientProvider client={client}>
        <MemoryRouter>
          <GeneratePanel lectureId={7} subjectId={1} lectureTitle="Linear Regression" hasSummary={hasSummary} />
        </MemoryRouter>
      </QueryClientProvider>,
    );
  }

  const block = (name: string) => screen.getByRole("heading", { name, level: 3 }).parentElement as HTMLElement;

  it("defaults to a new deck when the subject has none, and shows the estimate", async () => {
    renderPanel();
    expect(await screen.findByRole("heading", { name: "Make study material", level: 2 })).toBeInTheDocument();
    const select = await screen.findByRole("combobox", { name: "Deck" });
    expect(select).toHaveValue("new");
    expect(within(select).getByRole("option", { name: "New deck: Linear Regression" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Cards" })).toHaveValue("20");
    expect(screen.getByRole("combobox", { name: "Kinds" })).toHaveValue("mixed");
    expect((await screen.findAllByText("About $0.04 · up to $0.20")).length).toBe(3);
  });

  it("lists the subject's decks and defaults to the first", async () => {
    decks = [
      { id: 5, name: "Week 1" },
      { id: 6, name: "Week 2" },
    ];
    renderPanel();
    const select = await screen.findByRole("combobox", { name: "Deck" });
    await vi.waitFor(() => expect(select).toHaveValue("5"));
    expect(within(select).getAllByRole("option").map((o) => o.textContent)).toEqual([
      "Week 1",
      "Week 2",
      "New deck: Linear Regression",
    ]);
  });

  it("confirms, posts the choices, and moves focus to the status region", async () => {
    const user = userEvent.setup();
    renderPanel();
    await user.selectOptions(await screen.findByRole("combobox", { name: "Cards" }), "40");
    await user.selectOptions(screen.getByRole("combobox", { name: "Kinds" }), "cloze");
    await user.click(await screen.findByRole("button", { name: "Generate cards" }));
    expect(
      screen.getByText("Make about 40 cards for about $0.04? You have $4.50 of $5.00 left this month."),
    ).toBeInTheDocument();
    expect(posts()).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "Confirm" }));
    await vi.waitFor(() => expect(posts()).toHaveLength(1));
    expect(JSON.parse(posts()[0][1].body)).toEqual({ count: 40, kinds: "cloze", new_deck_name: "Linear Regression" });
    const region = within(block("Cards")).getByText("Generating… part 1 of 4").closest("[aria-live='polite']");
    expect(region).toHaveFocus();
    expect(region).toHaveAttribute("tabindex", "-1");
  });

  it("posts the chosen deck id", async () => {
    decks = [{ id: 5, name: "Week 1" }];
    const user = userEvent.setup();
    renderPanel();
    await vi.waitFor(async () => expect(await screen.findByRole("combobox", { name: "Deck" })).toHaveValue("5"));
    await user.click(await screen.findByRole("button", { name: "Generate cards" }));
    await user.click(screen.getByRole("button", { name: "Confirm" }));
    await vi.waitFor(() => expect(posts()).toHaveLength(1));
    expect(JSON.parse(posts()[0][1].body)).toEqual({ count: 20, kinds: "mixed", deck_id: 5 });
  });

  it("Escape cancels the confirm and returns focus to the button", async () => {
    const user = userEvent.setup();
    renderPanel();
    await user.click(await screen.findByRole("button", { name: "Generate quiz" }));
    expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(screen.getByRole("button", { name: "Generate quiz" })).toHaveFocus();
    expect(posts()).toHaveLength(0);
  });

  it("starts a quiz with the chosen count", async () => {
    const user = userEvent.setup();
    renderPanel();
    await user.selectOptions(await screen.findByRole("combobox", { name: "Questions" }), "5");
    await user.click(await screen.findByRole("button", { name: "Generate quiz" }));
    expect(screen.getByText(/Make a 5-question quiz for about \$0\.04/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Confirm" }));
    await vi.waitFor(() => expect(posts()).toHaveLength(1));
    expect(posts()[0][0]).toBe("/api/lectures/7/generate/quiz");
    expect(JSON.parse(posts()[0][1].body)).toEqual({ count: 5 });
  });

  it("shows progress while running, announced politely, and disables every Generate button", async () => {
    est.cards = estimate({ job: job("running", { progress: { done: 2, total: 4 } }) });
    renderPanel();
    const text = await screen.findByText("Generating… part 3 of 4");
    expect(text.closest("[aria-live='polite']")).not.toBeNull();
    expect(screen.getByRole("progressbar", { name: "Cards progress" })).toHaveAttribute("aria-valuenow", "2");
    expect(screen.getByText("Wait for the current job to finish.")).toBeInTheDocument();
    for (const name of ["Generate cards", "Generate quiz", "Generate"]) {
      expect(screen.getByRole("button", { name })).toBeDisabled();
    }
  });

  it("also waits while slide reading is running", async () => {
    readingState = { ...reading, job: job("running") };
    renderPanel();
    expect(await screen.findByText("Wait for the current job to finish.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Generate quiz" })).toBeDisabled();
  });

  it("links to the deck when cards are done", async () => {
    decks = [{ id: 5, name: "Week 1" }];
    est.cards = estimate({
      job: job("done", { result: { added: 18, weak: 3, dropped: { duplicate: 1 }, deck_id: 5 } }),
    });
    renderPanel();
    expect(await screen.findByText(/Added 18 cards to Week 1 \(3 weak\)\./)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Review them" })).toHaveAttribute("href", "/library/decks/5");
  });

  it("uses the singular for one card", async () => {
    est.cards = estimate({ job: job("done", { result: { added: 1, weak: 0, deck_id: 5 } }) });
    renderPanel();
    expect(await screen.findByText(/Added 1 card to the deck \(0 weak\)\./)).toBeInTheDocument();
  });

  it("says when every card was a duplicate", async () => {
    est.cards = estimate({ job: job("done", { result: { added: 0, weak: 0, dropped: { duplicate: 4 }, deck_id: 5 } }) });
    renderPanel();
    expect(await screen.findByText("No new cards: they're already in this deck.")).toBeInTheDocument();
  });

  it("says when no cards could be made", async () => {
    est.cards = estimate({ job: job("done", { result: { added: 0, weak: 0, dropped: { duplicate: 0 }, deck_id: 5 } }) });
    renderPanel();
    expect(await screen.findByText("No cards could be made from this lecture.")).toBeInTheDocument();
  });

  it("links to the quiz when it is ready", async () => {
    est.quiz = estimate({ job: job("done", { result: { added: 10, weak: 0, quiz_id: 9 } }) });
    renderPanel();
    expect(await screen.findByText(/Quiz ready\./)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Take it" })).toHaveAttribute("href", "/quiz/9");
  });

  it("says when no quiz could be made", async () => {
    est.quiz = estimate({ job: job("done", { result: { added: 0, weak: 0, quiz_id: null } }) });
    renderPanel();
    expect(await screen.findByText("No questions could be made from this lecture.")).toBeInTheDocument();
  });

  it("reports a finished summary and offers to generate again", async () => {
    est.summary = estimate({ job: job("done", { result: { added: 3, sections: 3 } }) });
    renderPanel(true);
    expect(await screen.findByText("Summary updated.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Generate again" })).toBeEnabled();
  });

  it("says when no summary could be made", async () => {
    est.summary = estimate({ job: job("done", { result: { added: 0, sections: 0 } }) });
    renderPanel(true);
    expect(await screen.findByText("No summary could be made from this lecture.")).toBeInTheDocument();
  });

  it("mentions parts Claude skipped", async () => {
    est.quiz = estimate({ job: job("done", { result: { added: 4, quiz_id: 9, skipped_groups: 1 } }) });
    est.summary = estimate({ job: job("done", { result: { added: 2, skipped_groups: 2 } }) });
    renderPanel();
    expect(await screen.findByText(/Quiz ready\..*Claude skipped 1 part of the lecture\./)).toBeInTheDocument();
    expect(await screen.findByText("Summary updated. Claude skipped 2 parts of the lecture.")).toBeInTheDocument();
  });

  it("holds Generate and Confirm while the estimate for new settings loads", async () => {
    const user = userEvent.setup();
    renderPanel();
    await user.click(await screen.findByRole("button", { name: "Generate quiz" }));
    expect(screen.getByRole("button", { name: "Confirm" })).toBeEnabled();
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    const before = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
      if (/generate\/quiz\?count=20/.test(url)) await gate;
      return before(url, init);
    });
    await user.selectOptions(screen.getByRole("combobox", { name: "Questions" }), "20");
    expect(await screen.findByText(/Make a 20-question quiz\? Working out the cost…/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm" })).toBeDisabled();
    expect(within(block("Quiz")).getByText("Working out the cost…")).toBeInTheDocument();
    release();
    await vi.waitFor(() => expect(screen.getByRole("button", { name: "Confirm" })).toBeEnabled());
    expect(screen.getByText(/Make a 20-question quiz for about \$0\.04/)).toBeInTheDocument();
  });

  it("offers Generate when there is no summary", async () => {
    renderPanel(false);
    expect(await screen.findByRole("button", { name: "Generate" })).toBeEnabled();
  });

  it("shows a failed job's error in an alert, with the partial count", async () => {
    est.cards = estimate({
      job: job("failed", { error: "Claude is unavailable right now.", result: { added: 6, weak: 0 } }),
    });
    renderPanel();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Claude is unavailable right now.");
    expect(alert).toHaveTextContent("6 cards were added before it stopped.");
  });

  it("says when it is already made and free", async () => {
    est.quiz = estimate({ cached_groups: 4, estimated_cost_usd: "0" });
    renderPanel();
    expect(await screen.findByText("Already made, so it's free to run again.")).toBeInTheDocument();
  });

  it("disables a block and says why when its worst case is over what's left", async () => {
    est.cards = estimate({
      worst_case_cost_usd: "0.6",
      budget: { cap_usd: "5.0", spent_usd: "4.5", remaining_usd: "0.5" },
    });
    renderPanel();
    const button = await screen.findByRole("button", { name: "Generate cards" });
    expect(button).toBeDisabled();
    expect(
      within(block("Cards")).getByText("This could cost up to $0.60, more than the $0.50 left this month."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Generate quiz" })).toBeEnabled();
  });

  it("shows API errors such as a used-up budget inline", async () => {
    postError = json(402, { error: { code: "budget_reached", message: "This month's AI budget is used up." } });
    const user = userEvent.setup();
    renderPanel();
    await user.click(await screen.findByRole("button", { name: "Generate quiz" }));
    await user.click(screen.getByRole("button", { name: "Confirm" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This month's AI budget is used up.");
  });

  it("explains the missing API key and offers no Generate buttons", async () => {
    configured = false;
    renderPanel();
    expect(
      await screen.findByText(
        "Making study material needs an Anthropic API key. Add ANTHROPIC_API_KEY to backend/.env and restart the backend.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});

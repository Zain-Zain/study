import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import StudyPage from "./StudyPage";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const card = (id: number, over: Record<string, unknown> = {}) => ({
  id,
  deck_id: 3,
  lecture_id: 7,
  lecture_title: "LR",
  source_slides: [id],
  type: "basic",
  front: `Front ${id}`,
  back: `Back ${id}`,
  status: "approved",
  origin: "ai",
  support: "supported",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
  deck_name: "Deck three",
  previews: { "0": 1, "1": 1, "2": 1, "3": 6, "4": 15, "5": 40 },
  is_new: true,
  ...over,
});

const dashboard = {
  due_count: 5,
  new_count: 9,
  reviewed_today: 0,
  streak_days: 0,
  activity: [],
  retention_30d: null,
  decks: [
    { id: 3, name: "Deck three", subject_id: 1, subject_name: "S", due_count: 2, new_count: 4, approved_count: 6, draft_count: 0 },
    { id: 4, name: "Deck four", subject_id: 1, subject_name: "S", due_count: 3, new_count: 5, approved_count: 8, draft_count: 0 },
  ],
};

describe("StudyPage", () => {
  const fetchMock = vi.fn();
  let queue: Record<string, unknown>;
  let reviewResponse: () => Response;

  const posts = () => fetchMock.mock.calls.filter(([u, init]) => init?.method === "POST" && String(u).includes("/review"));
  const deletes = () => fetchMock.mock.calls.filter(([, init]) => init?.method === "DELETE");

  beforeEach(() => {
    queue = { cards: [card(1), card(2, { type: "cloze", front: "A {{c1::hidden}} word", back: "" })], due_count: 0, new_count: 2, new_limit: 20, new_done_today: 0 };
    let reviewId = 100;
    reviewResponse = () =>
      json(201, { review_id: ++reviewId, card_id: 1, rating: 4, interval_days: 15, due_at: "x", easiness: 2.5, repetitions: 1 });
    fetchMock.mockReset();
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
      if (url.startsWith("/api/dashboard")) return json(200, dashboard);
      if (url.startsWith("/api/study/queue")) return json(200, queue);
      if (/^\/api\/cards\/\d+\/review$/.test(url) && init?.method === "POST") return reviewResponse();
      if (/^\/api\/reviews\/\d+$/.test(url) && init?.method === "DELETE") return json(200, { card_id: 1 });
      throw new Error(`unexpected ${init?.method ?? "GET"} ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => vi.unstubAllGlobals());

  function renderPage(path = "/study") {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    return render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path="/study" element={<StudyPage />} />
            <Route path="/" element={<p>Dashboard</p>} />
            <Route path="/settings" element={<p>Settings page</p>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
  }

  async function start() {
    await userEvent.click(await screen.findByRole("button", { name: "Start studying" }));
    await screen.findByText("Card 1 of 2");
  }

  it("lists decks with counts from the dashboard and preselects ?deck", async () => {
    renderPage("/study?deck=4");
    expect(await screen.findByRole("option", { name: "All decks (5 due, 9 new)" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Deck three · S (2 due, 4 new)" })).toBeInTheDocument();
    expect(screen.getByRole("combobox")).toHaveValue("4");
    await userEvent.click(screen.getByRole("button", { name: "Start studying" }));
    await screen.findByText("Card 1 of 2");
    expect(fetchMock.mock.calls.some(([u]) => /deck_id=4/.test(u) && /tz=/.test(u))).toBe(true);
  });

  it("reveals with space, hides cloze spans until then, and rates with a key", async () => {
    renderPage();
    await start();
    expect(screen.getByText("Front 1")).toHaveFocus();
    expect(screen.queryByText("Back 1")).not.toBeInTheDocument();
    await userEvent.keyboard("4");
    expect(posts()).toHaveLength(0);
    await userEvent.keyboard(" ");
    expect(screen.getByText("Back 1")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "4 Good, next in 15 days" })).toBeInTheDocument();
    await userEvent.keyboard("4");
    await screen.findByText("Card 2 of 2");
    expect(JSON.parse(posts()[0][1].body)).toEqual({ rating: 4, response_ms: expect.any(Number) });
    expect(screen.getByText(/\[…\]/)).toBeInTheDocument();
    expect(document.activeElement).toHaveTextContent("A […] word");
    await userEvent.keyboard(" ");
    expect(screen.getByText("hidden")).toBeInTheDocument();
  });

  it("sends one POST for repeated or concurrent keys", async () => {
    renderPage();
    await start();
    await userEvent.keyboard(" ");
    fireEvent.keyDown(window, { key: "4", repeat: true });
    fireEvent.keyDown(window, { key: "4" });
    fireEvent.keyDown(window, { key: "5" });
    await screen.findByText("Card 2 of 2");
    expect(posts()).toHaveLength(1);
  });

  it("undoes the last rating, announces it and hides Undo until the next rating", async () => {
    renderPage();
    await start();
    expect(screen.queryByRole("button", { name: "Undo" })).not.toBeInTheDocument();
    await userEvent.keyboard(" 4");
    await screen.findByText("Card 2 of 2");
    await userEvent.keyboard("u");
    await screen.findByText("Card 1 of 2");
    expect(deletes()[0][0]).toBe("/api/reviews/101");
    expect(screen.getByText("Undone.")).toBeInTheDocument();
    expect(screen.queryByText("Back 1")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Undo" })).not.toBeInTheDocument();
  });

  it("ignores keys while typing in a field", async () => {
    renderPage();
    await start();
    const input = document.createElement("input");
    document.body.append(input);
    input.focus();
    await userEvent.keyboard(" ");
    expect(screen.queryByText("Back 1")).not.toBeInTheDocument();
    input.remove();
  });

  it("shows an alert and skips a card that can't be rated", async () => {
    reviewResponse = () => json(409, { error: { code: "card_not_approved", message: "Approve this card before studying it." } });
    renderPage();
    await start();
    await userEvent.keyboard(" 4");
    expect(await screen.findByRole("alert")).toHaveTextContent("Approve this card before studying it.");
    expect(screen.getByText("Card 2 of 2")).toBeInTheDocument();
  });

  it("ends with counts per group and offers study more", async () => {
    renderPage();
    await start();
    await userEvent.keyboard(" 1");
    await screen.findByText("Card 2 of 2");
    await userEvent.keyboard(" 5");
    expect(await screen.findByText("Session done. 2 cards reviewed.")).toBeInTheDocument();
    expect(screen.getByText("Again 1 · Hard 0 · Good 0 · Easy 1")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Study more" }));
    await screen.findByText("Card 1 of 2");
    expect(fetchMock.mock.calls.filter(([u]) => u.startsWith("/api/study/queue"))).toHaveLength(2);
  });

  it("explains an empty queue, with the cap reason only when the cap was hit", async () => {
    queue = { cards: [], due_count: 0, new_count: 0, new_limit: 20, new_done_today: 20 };
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Start studying" }));
    expect(await screen.findByText("Nothing to study right now.")).toBeInTheDocument();
    expect(screen.getByText("You've reached today's new-card limit (20). Change it in Settings.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute("href", "/settings");
  });

  it("omits the cap reason when the limit is 0", async () => {
    queue = { cards: [], due_count: 0, new_count: 0, new_limit: 0, new_done_today: 0 };
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Start studying" }));
    expect(await screen.findByText("Nothing to study right now.")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText(/new-card limit/)).not.toBeInTheDocument());
  });

  it("keeps focus on the card and announces when Show answer is clicked", async () => {
    renderPage();
    await start();
    await userEvent.click(screen.getByRole("button", { name: "Show answer" }));
    expect(screen.getByText("Front 1")).toHaveFocus();
    expect(screen.getByText("Answer shown.")).toBeInTheDocument();
  });

  it("hides Undo and shows the message when undo is refused", async () => {
    renderPage();
    await start();
    await userEvent.keyboard(" 4");
    await screen.findByText("Card 2 of 2");
    fetchMock.mockImplementationOnce(async () => json(409, { error: { code: "nothing_to_undo", message: "There's nothing to undo." } }));
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("There's nothing to undo.");
    expect(screen.queryByRole("button", { name: "Undo" })).not.toBeInTheDocument();
    expect(document.activeElement).toHaveTextContent("A […] word");
  });

  it("keeps the session running when the dashboard refetch fails", async () => {
    renderPage();
    await start();
    const base = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) =>
      url.startsWith("/api/dashboard")
        ? json(500, { error: { code: "internal", message: "Boom" } })
        : base(url, init),
    );
    await userEvent.keyboard(" 4");
    await screen.findByText("Card 2 of 2");
    await waitFor(() => expect(fetchMock.mock.calls.filter(([u]) => u.startsWith("/api/dashboard")).length).toBeGreaterThan(1));
    expect(screen.getByText("Card 2 of 2")).toBeInTheDocument();
  });

  it("ends the session with the alert when the last card is gone", async () => {
    renderPage();
    await start();
    await userEvent.keyboard(" 4");
    await screen.findByText("Card 2 of 2");
    reviewResponse = () => json(404, { error: { code: "not_found", message: "Card not found." } });
    await userEvent.keyboard(" 4");
    expect(await screen.findByText("Session done. 1 card reviewed.")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Card not found.");
  });
});

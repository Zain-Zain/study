import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import DeckPage from "./DeckPage";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const subject = { id: 1, name: "Biology", created_at: "", updated_at: "" };

type C = ReturnType<typeof mk>;
const mk = (id: number, over: Record<string, unknown> = {}) => ({
  id,
  deck_id: 5,
  lecture_id: 7,
  lecture_title: "Linear Regression",
  source_slides: [3],
  type: "qa",
  front: `Question ${id}`,
  back: `Answer ${id}`,
  status: "draft",
  origin: "ai",
  support: "supported",
  created_at: "",
  updated_at: "",
  ...over,
});

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/library/decks/5"]}>
        <Routes>
          <Route path="/library/decks/:deckId" element={<DeckPage />} />
          <Route path="/library/subjects/:subjectId" element={<p>Subject page</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("DeckPage", () => {
  const fetchMock = vi.fn();
  let cards: C[];
  let patchError: Response | null;

  const counts = () => ({
    draft: cards.filter((c) => c.status === "draft").length,
    approved: cards.filter((c) => c.status === "approved").length,
    rejected: cards.filter((c) => c.status === "rejected").length,
  });
  const calls = (method: string) => fetchMock.mock.calls.filter(([, init]) => init?.method === method);

  beforeEach(() => {
    cards = [mk(1), mk(2), mk(3, { support: "weak" }), mk(4, { status: "approved" })];
    patchError = null;
    fetchMock.mockReset();
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      if (url === "/api/decks/5" && method === "GET") return json(200, { id: 5, subject_id: 1, name: "Midterm", counts: counts() });
      if (url === "/api/subjects/1") return json(200, subject);
      const list = /^\/api\/decks\/5\/cards\?status=(\w+)$/.exec(url);
      if (list && method === "GET") return json(200, cards.filter((c) => c.status === list[1]));
      if (url === "/api/decks/5/cards/approve" && method === "POST") {
        let n = 0;
        cards = cards.map((c) => (c.status === "draft" && c.support === "supported" ? (n++, { ...c, status: "approved" }) : c));
        return json(200, { approved: n });
      }
      if (url === "/api/decks/5/cards" && method === "POST") {
        const body = JSON.parse(init!.body as string);
        const card = mk(9, { ...body, status: "approved", origin: "user", lecture_id: null, lecture_title: null, source_slides: [] });
        cards = [...cards, card];
        return json(201, card);
      }
      const one = /^\/api\/cards\/(\d+)$/.exec(url);
      if (one && method === "PATCH") {
        if (patchError) return patchError.clone();
        const patch = JSON.parse(init!.body as string);
        cards = cards.map((c) => (c.id === Number(one[1]) ? { ...c, ...patch } : c));
        return json(200, cards.find((c) => c.id === Number(one[1])));
      }
      throw new Error(`unexpected ${method} ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => vi.unstubAllGlobals());

  it("shows breadcrumb, tabs with counts and the keys line", async () => {
    renderPage();
    expect(await screen.findByRole("heading", { level: 1, name: "Midterm" })).toBeInTheDocument();
    const crumbs = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(await within(crumbs).findByRole("link", { name: "Biology" })).toHaveAttribute("href", "/library/subjects/1");
    expect(screen.getByRole("tab", { name: "Drafts (3)" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "Approved (1)" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Rejected (0)" })).toBeInTheDocument();
    expect(await screen.findByText("Keys: j/k move · a approve · r reject · e edit")).toBeInTheDocument();
    expect(screen.getByText("Question 1")).toBeInTheDocument();
    expect(screen.getByText("Weak support")).toBeInTheDocument();
  });

  it("switches tabs", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("tab", { name: "Approved (1)" }));
    expect(await screen.findByText("Question 4")).toBeInTheDocument();
    expect(screen.queryByText("Question 1")).not.toBeInTheDocument();
  });

  it("moves selection with j/k and approves with a, moving to the next card", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Question 1");
    const item = (n: number) => screen.getByText(`Question ${n}`).closest("li")!;
    await user.keyboard("j");
    expect(item(1)).toHaveAttribute("aria-current", "true");
    await user.keyboard("j");
    expect(item(2)).toHaveAttribute("aria-current", "true");
    await user.keyboard("k");
    expect(item(1)).toHaveAttribute("aria-current", "true");

    await user.keyboard("a");
    await waitFor(() => expect(screen.queryByText("Question 1")).not.toBeInTheDocument());
    expect(calls("PATCH")[0][1].body).toBe(JSON.stringify({ status: "approved" }));
    expect(item(2)).toHaveAttribute("aria-current", "true");
    expect(await screen.findByRole("tab", { name: "Approved (2)" })).toBeInTheDocument();
  });

  it("rejects with r and edits with e, returning focus to the card", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Question 1");
    await user.keyboard("jr");
    await waitFor(() => expect(screen.queryByText("Question 1")).not.toBeInTheDocument());
    expect(await screen.findByRole("tab", { name: "Rejected (1)" })).toBeInTheDocument();

    await user.keyboard("e");
    const front = await screen.findByLabelText("Front");
    expect(front).toHaveValue("Question 2");
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByLabelText("Front")).not.toBeInTheDocument());
    await waitFor(() => expect(screen.getByText("Question 2").closest("li")).toHaveFocus());
  });

  it("ignores shortcuts while typing in the editor", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Question 1");
    await user.keyboard("je");
    await user.type(await screen.findByLabelText("Front"), "jkar");
    expect(calls("PATCH")).toHaveLength(0);
    expect(screen.getByLabelText("Front")).toHaveValue("Question 1jkar");
  });

  it("saves an edit and shows server validation inline", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Question 1");
    await user.keyboard("je");
    patchError = json(422, { error: { code: "validation_error", message: "Invalid.", fields: { back: "Question cards need an answer." } } });
    await user.clear(await screen.findByLabelText("Back"));
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Question cards need an answer.");

    patchError = null;
    await user.type(screen.getByLabelText("Back"), "Fixed");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Fixed")).toBeInTheDocument();
  });

  it("confirms before approving all supported drafts", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Approve all supported drafts" }));
    expect(calls("POST")).toHaveLength(0);
    expect(screen.getByRole("alert")).toHaveTextContent("Approve 2 supported drafts?");
    await user.click(screen.getByRole("button", { name: "Confirm" }));
    expect(await screen.findByText("Approved 2 cards.")).toBeInTheDocument();
    expect(JSON.parse(calls("POST")[0][1].body)).toEqual({ supported_drafts: true });
    expect(await screen.findByRole("tab", { name: "Drafts (1)" })).toBeInTheDocument();
  });

  it("creates a new card", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "New card" }));
    await user.type(screen.getByLabelText("Front"), "Mine");
    await user.type(screen.getByLabelText("Back"), "Yours");
    await user.click(screen.getByRole("button", { name: "Add card" }));
    expect(await screen.findByText("Card added to Approved.")).toBeInTheDocument();
    expect(JSON.parse(calls("POST")[0][1].body)).toEqual({ type: "qa", front: "Mine", back: "Yours" });
    expect(await screen.findByRole("tab", { name: "Approved (2)" })).toBeInTheDocument();
  });

  it("shows the drafts empty state with a link to the subject", async () => {
    cards = [];
    renderPage();
    expect(await screen.findByText("No drafts. Generate cards from a lecture page.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to subject" })).toHaveAttribute("href", "/library/subjects/1");
  });

  it("renames and deletes with an inline confirm", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Delete deck" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Delete 'Midterm'");
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await user.click(screen.getByRole("button", { name: "Rename deck" }));
    expect(screen.getByRole("textbox", { name: "Deck name" })).toHaveValue("Midterm");
  });

  it("restores focus to New card after cancel and after add", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "New card" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "New card" })).toHaveFocus());

    await user.click(screen.getByRole("button", { name: "New card" }));
    await user.type(screen.getByLabelText("Front"), "Mine");
    await user.click(screen.getByRole("button", { name: "Add card" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "New card" })).toHaveFocus());
  });

  it("moves focus to the next card and announces after approving with the button", async () => {
    const user = userEvent.setup();
    renderPage();
    const first = (await screen.findByText("Question 1")).closest("li")!;
    await user.click(within(first).getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(screen.queryByText("Question 1")).not.toBeInTheDocument());
    await waitFor(() => expect(screen.getByText("Question 2").closest("li")).toHaveFocus());
    expect(screen.getByRole("status")).toHaveTextContent("Approved. 2 cards left.");
  });

  it("focuses the tab list when the last card leaves", async () => {
    cards = [mk(1)];
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Question 1");
    await user.keyboard("jr");
    await waitFor(() => expect(screen.getByRole("tablist")).toHaveFocus());
    expect(screen.getByRole("status")).toHaveTextContent("Rejected. 0 cards left.");
  });

  it("ignores a held key: a repeat keydown does nothing", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Question 1");
    await user.keyboard("j");
    fireEvent.keyDown(window, { key: "a", repeat: true });
    fireEvent.keyDown(window, { key: "r", repeat: true });
    expect(calls("PATCH")).toHaveLength(0);
    expect(screen.getByText("Question 1")).toBeInTheDocument();
  });

  it("keeps the card and announces nothing when approving fails", async () => {
    patchError = json(500, { error: { code: "internal_error", message: "Something went wrong." } });
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Question 1");
    await user.keyboard("ja");
    await waitFor(() => expect(calls("PATCH")).toHaveLength(1));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("Question 1")).toBeInTheDocument();
    expect(screen.getByText("Question 1").closest("li")).toHaveAttribute("aria-current", "true");
    expect(screen.getByRole("status")).not.toHaveTextContent("Approved");
  });

  it("j moves real focus to the selected card", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByText("Question 1");
    await user.keyboard("jj");
    expect(screen.getByText("Question 2").closest("li")).toHaveFocus();
  });

  it("shows new and due info on approved cards", async () => {
    const user = userEvent.setup();
    const soon = new Date();
    soon.setDate(soon.getDate() + 10);
    cards = [
      mk(4, { status: "approved" }),
      mk(5, { status: "approved", due_at: new Date(Date.now() - 3600_000).toISOString(), interval_days: 6, repetitions: 2 }),
      mk(6, { status: "approved", due_at: soon.toISOString(), interval_days: 37, repetitions: 3 }),
    ];
    renderPage();
    await user.click(await screen.findByRole("tab", { name: "Approved (3)" }));
    expect(await screen.findByText("New")).toBeInTheDocument();
    expect(screen.getByText("Due today · every 6d")).toBeInTheDocument();
    const short = soon.toLocaleDateString(undefined, { day: "numeric", month: "short" });
    expect(screen.getByText(`Due ${short} · every 1.2mo`)).toBeInTheDocument();
  });
});

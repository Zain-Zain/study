import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import QuizPage from "./QuizPage";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const quiz = (id: number, over: Record<string, unknown> = {}) => ({
  id,
  lecture_id: 7,
  lecture_title: "Linear Regression",
  title: `Quiz ${id}`,
  question_count: 10,
  last_score: null,
  created_at: "",
  ...over,
});

describe("QuizPage", () => {
  const fetchMock = vi.fn();
  let quizzes: ReturnType<typeof quiz>[];

  beforeEach(() => {
    quizzes = [quiz(2, { last_score: { correct: 7, total: 10 } }), quiz(1, { question_count: 1 })];
    fetchMock.mockReset();
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
      if (url === "/api/quizzes" && !init?.method) return json(200, quizzes);
      if (url === "/api/quizzes/2" && init?.method === "DELETE") {
        quizzes = quizzes.filter((q) => q.id !== 2);
        return new Response(null, { status: 204 });
      }
      throw new Error(`unexpected ${init?.method ?? "GET"} ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => vi.unstubAllGlobals());

  function renderPage() {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    return render(
      <QueryClientProvider client={client}>
        <MemoryRouter>
          <QuizPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );
  }

  it("lists quizzes with the last score or 'Not taken yet'", async () => {
    renderPage();
    const link = await screen.findByRole("link", { name: "Quiz 2" });
    expect(link).toHaveAttribute("href", "/quiz/2");
    expect(screen.getByText(/10 questions · 7 \/ 10/)).toBeInTheDocument();
    expect(screen.getByText(/1 question · Not taken yet/)).toBeInTheDocument();
    expect(screen.getAllByText(/Linear Regression/)).toHaveLength(2);
  });

  it("shows the empty state", async () => {
    quizzes = [];
    renderPage();
    expect(await screen.findByText("No quizzes yet. Make one from a lecture page.")).toBeInTheDocument();
  });

  it("asks before deleting; Cancel returns focus to Delete", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Delete Quiz 2" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Delete 'Quiz 2'? This can't be undone.");
    expect(fetchMock.mock.calls.some(([, i]) => i?.method === "DELETE")).toBe(false);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("button", { name: "Delete Quiz 2" })).toHaveFocus();
  });

  it("deletes, announces it and moves focus to the announcement", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Delete Quiz 2" }));
    await user.click(screen.getByRole("button", { name: "Delete" }));
    const note = await screen.findByText("Deleted 'Quiz 2'.");
    expect(note).toHaveFocus();
    expect(note).toHaveAttribute("aria-live", "polite");
    expect(screen.queryByRole("link", { name: "Quiz 2" })).not.toBeInTheDocument();
  });
});

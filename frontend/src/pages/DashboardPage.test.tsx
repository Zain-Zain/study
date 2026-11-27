import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import DashboardPage from "./DashboardPage";

const activity = Array.from({ length: 14 }, (_, i) => ({
  date: `2026-11-${String(14 + i).padStart(2, "0")}`,
  reviews: i === 13 ? 4 : 0,
}));
const base = {
  due_count: 5,
  new_count: 7,
  reviewed_today: 4,
  streak_days: 1,
  activity,
  decks: [
    { id: 3, name: "Cells", subject_id: 1, subject_name: "Biology", due_count: 5, new_count: 7, approved_count: 20, draft_count: 2 },
    { id: 4, name: "Genes", subject_id: 1, subject_name: "Biology", due_count: 0, new_count: 0, approved_count: 3, draft_count: 0 },
  ],
  recent_quizzes: [
    { id: 9, title: "Cell quiz", lecture_title: "Intro", last_score: { correct: 3, total: 4 }, created_at: "" },
    { id: 10, title: "Gene quiz", lecture_title: null, last_score: null, created_at: "" },
  ],
  retention_30d: 0.846,
};

function renderWith(body: unknown) {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } })));
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("DashboardPage", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("shows stats, study link, decks and quizzes", async () => {
    renderWith(base);
    expect(await screen.findByRole("link", { name: "Study now (12)" })).toHaveAttribute("href", "/study");
    expect(screen.getByText("85%")).toBeInTheDocument();
    expect(screen.getByText("1 day")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Cells" })).toHaveAttribute("href", "/library/decks/3");
    expect(screen.getByRole("link", { name: "2 to review" })).toHaveAttribute("href", "/library/decks/3");
    expect(screen.getByRole("link", { name: "Study Cells" })).toHaveAttribute("href", "/study?deck=3");
    expect(screen.getByRole("link", { name: "Cell quiz" })).toHaveAttribute("href", "/quiz/9");
    expect(screen.getByText("3 / 4")).toBeInTheDocument();
    expect(screen.getByText("Not taken yet")).toBeInTheDocument();
    const rows = within(screen.getByRole("table", { name: "Reviews per day, last 14 days" })).getAllByRole("row");
    expect(rows).toHaveLength(15);
    expect(screen.queryByText("No reviews in the last 14 days.")).not.toBeInTheDocument();
  });

  it("handles nothing due, no retention, no activity, no quizzes", async () => {
    renderWith({ ...base, due_count: 0, new_count: 0, retention_30d: null, recent_quizzes: [], activity: activity.map((a) => ({ ...a, reviews: 0 })) });
    expect(await screen.findByText("Nothing due")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Study now/ })).not.toBeInTheDocument();
    expect(screen.getByText("—", { selector: "dd" })).toBeInTheDocument();
    expect(screen.getByText("No reviews in the last 14 days.")).toBeInTheDocument();
    expect(screen.getByText("No quizzes yet.")).toBeInTheDocument();
  });

  it("shows only the empty state with no decks", async () => {
    renderWith({ ...base, decks: [] });
    expect(await screen.findByText("Nothing here yet. Upload a lecture in the Library to get started.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to Library" })).toHaveAttribute("href", "/library");
    expect(screen.queryByText("Due today")).not.toBeInTheDocument();
  });
});

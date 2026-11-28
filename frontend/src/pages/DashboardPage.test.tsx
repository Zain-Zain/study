import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { level } from "../lib/activity";
import DashboardPage from "./DashboardPage";

// a year of days ending 2026-11-27, with real activity on the last two
const activity = Array.from({ length: 365 }, (_, i) => {
  const date = new Date(Date.UTC(2026, 10, 27) - (364 - i) * 86_400_000).toISOString().slice(0, 10);
  return { date, reviews: i === 364 ? 4 : 0, quiz_answers: i === 363 ? 2 : 0 };
});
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
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const data = url.startsWith("/api/dashboard") ? body : [];
      return new Response(JSON.stringify(data), { status: 200, headers: { "Content-Type": "application/json" } });
    }),
  );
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
    expect(await screen.findByRole("link", { name: "Start studying" })).toHaveAttribute("href", "/study");
    expect(screen.queryByText(/to study today/)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "github" })).toHaveAttribute("href", "https://github.com/Zain-Zain");
    expect(screen.queryByText("85%")).not.toBeInTheDocument(); // retention isn't shown any more
    expect(screen.getByText("1 day")).toBeInTheDocument();
    expect(screen.getByText("Go over")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Cells" })).toHaveAttribute("href", "/library/decks/3");
    expect(screen.getByRole("link", { name: "2 to review" })).toHaveAttribute("href", "/library/decks/3");
    expect(screen.getByRole("link", { name: "Study Cells" })).toHaveAttribute("href", "/study?deck=3");
    expect(screen.getByRole("link", { name: "Cell quiz" })).toHaveAttribute("href", "/quiz/9");
    expect(screen.getByText("3 / 4")).toBeInTheDocument();
    expect(screen.getByText("Not taken yet")).toBeInTheDocument();
    const grid = screen.getByRole("img", { name: "Study activity over the last 12 months: 2 days with activity" });
    expect(grid.children).toHaveLength(4 + 365); // 2025-11-28 is a Friday, so 4 blank cells line it up under Mon-Thu
    expect(grid.querySelector('[title^="4 cards reviewed"]')).toHaveAttribute("data-level", "4");
    expect(grid.querySelector('[title^="2 quiz answers"]')).toHaveAttribute("data-level", "2");
    expect(grid.querySelectorAll('[data-level="0"]')).toHaveLength(363);
    expect(screen.queryByText(/study actions/)).not.toBeInTheDocument();
  });

  it("handles nothing due, no retention, no activity, no quizzes", async () => {
    renderWith({ ...base, due_count: 0, new_count: 0, retention_30d: null, recent_quizzes: [], activity: activity.map((a) => ({ ...a, reviews: 0, quiz_answers: 0 })) });
    expect(await screen.findByText("No quizzes yet")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Start studying" })).not.toBeInTheDocument();
    expect(screen.getByRole("img", { name: /0 days with activity/ }).querySelector('[data-level]:not([data-level="0"])')).toBeNull();
    expect(screen.getByText("No quizzes yet")).toBeInTheDocument();
  });

  it("shows only the empty state with no decks", async () => {
    renderWith({ ...base, decks: [] });
    expect(await screen.findByRole("link", { name: "Go to Library" })).toHaveAttribute("href", "/library");
    expect(screen.queryByText("Go over")).not.toBeInTheDocument();
  });

  it("scales intensity to the busiest day", () => {
    expect([0, 1, 3, 5, 8, 9, 20].map((n) => level(n, 20))).toEqual([0, 1, 1, 1, 2, 2, 4]);
    expect(level(0, 0)).toBe(0);
    expect(level(1, 1)).toBe(4);
  });
});

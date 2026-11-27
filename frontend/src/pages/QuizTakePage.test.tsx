import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import QuizTakePage from "./QuizTakePage";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const question = (id: number) => ({
  id,
  position: id,
  stem: `Stem ${id}`,
  options: [`Alpha ${id}`, `Beta ${id}`, `Gamma ${id}`, `Delta ${id}`],
  difficulty: "medium",
  source_slides: [id],
});

// Question n's correct option is index (n - 1) % 4, so answering option 1 is right only for question 1.
const correctIndex = (qid: number) => (qid - 1) % 4;

describe("QuizTakePage", () => {
  const fetchMock = vi.fn();
  let questions: ReturnType<typeof question>[];
  let answerError: Response | null;

  const answers = () => fetchMock.mock.calls.filter(([, init]) => init?.method === "POST");

  beforeEach(() => {
    questions = [question(1), question(2)];
    answerError = null;
    fetchMock.mockReset();
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
      if (url === "/api/quizzes/3") return json(200, { id: 3, lecture_id: 7, lecture_title: "LR", title: "Week 1 quiz", questions });
      if (url === "/api/quizzes/404") return json(404, { error: { code: "not_found", message: "Quiz not found." } });
      const m = /^\/api\/quizzes\/3\/questions\/(\d+)\/answer$/.exec(url);
      if (m && init?.method === "POST") {
        if (answerError) return answerError;
        const qid = Number(m[1]);
        const chosen = JSON.parse(init.body as string).chosen_index;
        return json(200, {
          correct: chosen === correctIndex(qid),
          correct_index: correctIndex(qid),
          explanation: `Because of ${qid}.`,
          source_slides: [qid + 10],
        });
      }
      throw new Error(`unexpected ${init?.method ?? "GET"} ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => vi.unstubAllGlobals());

  function renderPage(id = 3) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    return render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={[`/quiz/${id}`]}>
          <Routes>
            <Route path="/quiz/:quizId" element={<QuizTakePage />} />
            <Route path="/quiz" element={<p>Quiz list</p>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
  }

  it("shows one question at a time with a breadcrumb and numbered options", async () => {
    renderPage();
    expect(await screen.findByRole("heading", { name: "Stem 1" })).toBeInTheDocument();
    expect(screen.getByText("Question 1 of 2")).toBeInTheDocument();
    expect(screen.queryByText("Stem 2")).not.toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Breadcrumb" })).toHaveTextContent("QuizWeek 1 quiz");
    const group = screen.getByRole("radiogroup", { name: "Stem 1" });
    expect(group).toBeInTheDocument();
    expect(screen.getAllByRole("radio")).toHaveLength(4);
    expect(screen.getByRole("radio", { name: /Alpha 1/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Check" })).toBeDisabled();
  });

  it("keys 1-4 pick an option and Enter checks", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("heading", { name: "Stem 1" });
    await user.keyboard("3");
    expect(screen.getByRole("radio", { name: /Gamma 1/ })).toBeChecked();
    await user.keyboard("1");
    expect(screen.getByRole("radio", { name: /Alpha 1/ })).toBeChecked();
    await user.keyboard("{Enter}");
    expect(await screen.findByText("Correct.")).toBeInTheDocument();
    expect(JSON.parse(answers()[0][1].body)).toEqual({ chosen_index: 0 });
  });

  it("ignores the keys while typing in a text field or select", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("heading", { name: "Stem 1" });
    const input = document.createElement("input");
    document.body.append(input);
    input.focus();
    await user.keyboard("2{Enter}");
    expect(screen.getAllByRole("radio").some((r) => (r as HTMLInputElement).checked)).toBe(false);
    expect(answers()).toHaveLength(0);
    input.remove();
  });

  it("ignores repeated keys for choosing and checking", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("heading", { name: "Stem 1" });
    fireEvent.keyDown(window, { key: "2", repeat: true });
    for (const radio of screen.getAllByRole("radio")) expect(radio).not.toBeChecked();
    await user.keyboard("2");
    expect(screen.getByRole("radio", { name: /Beta 1/ })).toBeChecked();
    fireEvent.keyDown(window, { key: "Enter", repeat: true });
    expect(answers()).toHaveLength(0);
    fireEvent.keyDown(window, { key: "Enter" });
    await waitFor(() => expect(answers()).toHaveLength(1));
  });

  it("Enter does nothing until an option is chosen", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("heading", { name: "Stem 1" });
    await user.keyboard("{Enter}");
    expect(answers()).toHaveLength(0);
  });

  it("after a wrong answer, marks both options with text and moves focus to the feedback", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("heading", { name: "Stem 1" });
    await user.keyboard("2");
    await user.click(screen.getByRole("button", { name: "Check" }));
    const feedback = (await screen.findByText("Not quite. The correct answer is 1.")).closest("[aria-live]");
    expect(feedback).toHaveFocus();
    expect(feedback).toHaveTextContent("Because of 1.");
    expect(screen.getByText("Correct")).toBeInTheDocument();
    expect(screen.getByText("Your answer")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /Alpha 1/ }).closest("label")).toHaveTextContent("Correct");
    expect(screen.getByRole("radio", { name: /Beta 1/ }).closest("label")).toHaveTextContent("Your answer");
    for (const radio of screen.getAllByRole("radio")) expect(radio).toBeDisabled();
    expect(screen.getByRole("link", { name: "Slide 11" })).toHaveAttribute("href", "/library/lectures/7#slide-11");
  });

  it("keys do not change the answer once it is checked", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("heading", { name: "Stem 1" });
    await user.keyboard("1{Enter}");
    await screen.findByText("Correct.");
    await user.keyboard("3");
    expect(screen.getByRole("radio", { name: /Alpha 1/ })).toBeChecked();
  });

  it("Enter continues after an answer and focus lands on the next stem", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("heading", { name: "Stem 1" });
    await user.keyboard("1{Enter}");
    await screen.findByText("Correct.");
    await user.keyboard("{Enter}");
    const stem = await screen.findByRole("heading", { name: "Stem 2" });
    expect(stem).toHaveFocus();
    expect(screen.getByText("Question 2 of 2")).toBeInTheDocument();
    expect(answers()).toHaveLength(1);
  });

  it("Next button works too, and does not double-fire with Enter on the button", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("heading", { name: "Stem 1" });
    await user.keyboard("1{Enter}");
    await screen.findByText("Correct.");
    screen.getByRole("button", { name: "Next" }).focus();
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("heading", { name: "Stem 2" })).toBeInTheDocument();
    expect(screen.getByText("Question 2 of 2")).toBeInTheDocument();
  });

  it("ends with the score, and Try again restarts from question 1", async () => {
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("heading", { name: "Stem 1" });
    await user.keyboard("1{Enter}");
    await screen.findByText("Correct.");
    await user.keyboard("{Enter}");
    await screen.findByRole("heading", { name: "Stem 2" });
    await user.keyboard("1{Enter}"); // wrong: Stem 2's answer is option 2
    await screen.findByText("Not quite. The correct answer is 2.");
    expect(screen.getByRole("button", { name: "See score" })).toBeInTheDocument();
    await user.keyboard("{Enter}");
    const score = await screen.findByText("Score 1 / 2");
    expect(score.closest("[aria-live]")).toHaveFocus();
    expect(screen.getByRole("link", { name: "Back to quizzes" })).toHaveAttribute("href", "/quiz");

    await user.click(screen.getByRole("button", { name: "Try again" }));
    const stem = await screen.findByRole("heading", { name: "Stem 1" });
    expect(stem).toHaveFocus();
    expect(screen.getByText("Question 1 of 2")).toBeInTheDocument();
    expect(screen.getAllByRole("radio").some((r) => (r as HTMLInputElement).checked)).toBe(false);
    await user.keyboard("1{Enter}");
    await screen.findByText("Correct.");
    expect(answers()).toHaveLength(3);
  });

  it("shows an error inline and lets you try the check again", async () => {
    answerError = json(500, { error: { code: "internal", message: "Something broke." } });
    const user = userEvent.setup();
    renderPage();
    await screen.findByRole("heading", { name: "Stem 1" });
    await user.keyboard("1{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Something broke.");
    expect(screen.getByRole("button", { name: "Check" })).toBeEnabled();
  });

  it("says when the quiz doesn't exist", async () => {
    renderPage(404);
    expect(await screen.findByText(/This quiz doesn't exist/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to quizzes" })).toBeInTheDocument();
  });

  it("handles a quiz with no questions", async () => {
    questions = [];
    renderPage();
    expect(await screen.findByText(/This quiz has no questions/)).toBeInTheDocument();
  });
});

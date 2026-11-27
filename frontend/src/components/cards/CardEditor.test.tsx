import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { ApiError } from "../../services/api";
import type { Card } from "../../types/api";
import { CardEditor } from "./CardEditor";
import { CardView } from "./CardView";
import { SlideChips } from "./SlideChips";

function setup(error: unknown = null) {
  const onSubmit = vi.fn();
  const onCancel = vi.fn();
  render(
    <CardEditor submitLabel="Save" pending={false} error={error} onSubmit={onSubmit} onCancel={onCancel} onEdit={() => {}} />,
  );
  return { onSubmit, onCancel };
}

describe("CardEditor", () => {
  it("submits type, front and back", async () => {
    const user = userEvent.setup();
    const { onSubmit } = setup();
    await user.type(screen.getByLabelText("Front"), "What is OLS?");
    await user.type(screen.getByLabelText("Back"), "Least squares");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(onSubmit).toHaveBeenCalledWith({ type: "qa", front: "What is OLS?", back: "Least squares" });
  });

  it("shows the back field error inline", () => {
    setup(new ApiError(422, "validation_error", "Invalid.", { back: "Question cards need an answer." }));
    expect(screen.getByRole("alert")).toHaveTextContent("Question cards need an answer.");
    expect(screen.getByLabelText("Back")).toHaveAttribute("aria-invalid", "true");
  });

  it("shows the invalid cloze message under the front", () => {
    const message = "Cloze cards need 1 or 2 {{c1::hidden}} parts and some visible words.";
    setup(new ApiError(422, "invalid_cloze", message));
    expect(screen.getByRole("alert")).toHaveTextContent(message);
    expect(screen.getByLabelText("Front")).toHaveAttribute("aria-invalid", "true");
  });

  it("cancels on Escape", async () => {
    const user = userEvent.setup();
    const { onCancel } = setup();
    await user.type(screen.getByLabelText("Front"), "x{Escape}");
    expect(onCancel).toHaveBeenCalled();
  });
});

const card = (over: Partial<Card> = {}): Card => ({
  id: 1,
  deck_id: 1,
  lecture_id: 7,
  lecture_title: "Linear Regression",
  source_slides: [3, 12],
  type: "qa",
  front: "What is OLS?",
  back: "Least squares",
  status: "draft",
  origin: "ai",
  support: "supported",
  due_at: null,
  interval_days: 0,
  repetitions: 0,
  created_at: "",
  updated_at: "",
  ...over,
});

describe("CardView", () => {
  it("highlights cloze spans without braces", () => {
    render(<MemoryRouter><CardView card={card({ type: "cloze", front: "OLS minimises {{c1::squared residuals}} always", back: "" })} /></MemoryRouter>);
    const mark = screen.getByText("squared residuals");
    expect(mark.tagName).toBe("MARK");
    expect(screen.queryByText(/\{\{/)).not.toBeInTheDocument();
  });

  it("highlights a cloze span that runs across a line break", () => {
    const { container } = render(
      <MemoryRouter>
        <CardView card={card({ type: "cloze", front: "OLS minimises {{c1::squared\nresiduals}} always", back: "" })} />
      </MemoryRouter>,
    );
    expect(container.querySelector("mark")?.textContent).toBe("squared\nresiduals");
    expect(container.textContent).not.toMatch(/\{\{/);
  });

  it("shows weak badge, chips and lecture title", () => {
    render(<MemoryRouter><CardView card={card({ support: "weak" })} /></MemoryRouter>);
    expect(screen.getByText("Weak support")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Slide 12" })).toHaveAttribute("href", "/library/lectures/7#slide-12");
    expect(screen.getByText("Linear Regression")).toBeInTheDocument();
  });

  it("says lecture deleted when the lecture is gone", () => {
    render(<MemoryRouter><CardView card={card({ lecture_id: null, lecture_title: null })} /></MemoryRouter>);
    expect(screen.getByText("lecture deleted")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Slide 3" })).not.toBeInTheDocument();
    expect(screen.getByText("S3")).toBeInTheDocument();
  });
});

describe("SlideChips", () => {
  it("renders nothing for no slides", () => {
    const { container } = render(<MemoryRouter><SlideChips lectureId={1} slides={[]} /></MemoryRouter>);
    expect(container).toBeEmptyDOMElement();
  });
});

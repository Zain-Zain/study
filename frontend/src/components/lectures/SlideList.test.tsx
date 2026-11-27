import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Slide } from "../../types/api";
import { SlideList } from "./SlideList";

const slide = (number: number, over: Partial<Slide> = {}): Slide => ({
  number,
  text: "",
  blocks: [],
  char_count: 0,
  image_coverage: 0.9,
  needs_vision: true,
  has_image: true,
  vision_text: null,
  vision_description: null,
  vision_error: null,
  ...over,
});

describe("SlideList reading", () => {
  it("shows what Claude read and swaps the badge", () => {
    render(
      <SlideList
        lectureId={7}
        slides={[
          slide(1, { vision_text: "y = mx + c\nslope", vision_description: "A line through points." }),
          slide(2),
        ]}
      />,
    );
    const items = screen.getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Read by Claude");
    expect(screen.getByText(/y = mx \+ c/)).toHaveClass("whitespace-pre-wrap");
    expect(screen.getByText("What the slide shows")).toBeInTheDocument();
    expect(screen.getByText("A line through points.")).toHaveClass("whitespace-pre-wrap");
    // sits under the page's h2 "Slides", so no skipped level
    expect(screen.getByRole("heading", { level: 3, name: "Read by Claude" })).toBeInTheDocument();
    expect(screen.getAllByText("Needs image reading")).toHaveLength(1);
    expect(items[1]).toHaveTextContent("Needs image reading");
  });

  it("shows a reading error on the slide", () => {
    render(<SlideList lectureId={7} slides={[slide(1, { vision_error: "Claude declined to process this content." })]} />);
    expect(screen.getByText("Claude declined to process this content.")).toBeInTheDocument();
    expect(screen.getByText("Needs image reading")).toBeInTheDocument();
  });

  it("counts a text-free slide as read and still shows its description", () => {
    render(<SlideList lectureId={7} slides={[slide(1, { vision_text: "", vision_description: "A bar chart." })]} />);
    expect(screen.getAllByText("Read by Claude")).toHaveLength(2);
    expect(screen.queryByText("Needs image reading")).not.toBeInTheDocument();
    expect(screen.getByText("A bar chart.")).toBeInTheDocument();
    expect(document.querySelector("p.font-serif")).toBeNull(); // no empty text paragraph
  });
});

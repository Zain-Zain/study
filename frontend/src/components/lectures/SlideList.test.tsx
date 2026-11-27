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
    expect(screen.getByText("A line through points.")).toBeInTheDocument();
    expect(screen.getAllByText("Needs image reading")).toHaveLength(1);
    expect(items[1]).toHaveTextContent("Needs image reading");
  });

  it("shows a reading error on the slide", () => {
    render(<SlideList lectureId={7} slides={[slide(1, { vision_error: "Claude declined to process this content." })]} />);
    expect(screen.getByText("Claude declined to process this content.")).toBeInTheDocument();
    expect(screen.getByText("Needs image reading")).toBeInTheDocument();
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import LecturePage from "./LecturePage";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const subject = { id: 1, name: "Biology", created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" };

const detail = (over: Record<string, unknown> = {}) => ({
  id: 7,
  subject_id: 1,
  title: "Linear Regression",
  original_filename: "lr.pdf",
  page_count: 2,
  size_bytes: 1000,
  status: "ready",
  error: null,
  needs_vision_count: 1,
  progress: null,
  created_at: "2026-03-04T10:00:00Z",
  updated_at: "2026-03-04T10:00:00Z",
  warnings: [],
  ...over,
});

const slide = (number: number, over: Record<string, unknown> = {}) => ({
  number,
  text: "",
  blocks: [],
  char_count: 100,
  image_coverage: 0,
  needs_vision: false,
  has_image: true,
  vision_text: null,
  ...over,
});

const slides = [
  slide(4, {
    blocks: [
      { type: "heading", text: "Least squares", level: null, rows: null },
      { type: "paragraph", text: "We minimise the residuals.", level: null, rows: null },
      { type: "bullet", text: "Top bullet", level: 0, rows: null },
      { type: "bullet", text: "Nested bullet", level: 1, rows: null },
      { type: "bullet", text: "Second top bullet", level: 0, rows: null },
      { type: "code", text: "model.fit(X, y)", level: null, rows: null },
      {
        type: "table",
        text: "",
        level: null,
        rows: [
          ["Feature", "Weight"],
          ["Age", "0.4"],
        ],
      },
    ],
  }),
  slide(5, { needs_vision: true }),
];

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/library/lectures/7"]}>
        <Routes>
          <Route path="/library/lectures/:lectureId" element={<LecturePage />} />
          <Route path="/library/subjects/:subjectId" element={<p>Subject page</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("LecturePage", () => {
  const fetchMock = vi.fn();
  let lecture: ReturnType<typeof detail>;

  beforeEach(() => {
    lecture = detail();
    fetchMock.mockReset();
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
      if (url === "/api/subjects/1") return json(200, subject);
      if (url === "/api/lectures/7" && !init?.method) return json(200, lecture);
      if (url === "/api/lectures/7/slides") return json(200, slides);
      if (url === "/api/lectures/7" && init?.method === "PATCH") {
        const { title } = JSON.parse(init.body as string);
        lecture = { ...lecture, title };
        return json(200, lecture);
      }
      if (url === "/api/lectures/7" && init?.method === "DELETE") return new Response(null, { status: 204 });
      throw new Error(`unexpected ${init?.method ?? "GET"} ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows progress while processing", async () => {
    lecture = detail({ status: "processing", progress: { done: 12, total: 35 } });
    renderPage();
    const bar = await screen.findByRole("progressbar");
    expect(bar).toHaveAttribute("aria-valuenow", "12");
    expect(bar).toHaveAttribute("aria-valuemax", "35");
    expect(screen.getByText("Reading slide 12 of 35")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => url === "/api/lectures/7/slides")).toBe(false);
  });

  it("shows a placeholder instead of a broken image when a slide has no picture", async () => {
    const base = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) =>
      url === "/api/lectures/7/slides" ? json(200, [slide(4, { has_image: false }), slide(5)]) : base(url, init),
    );
    renderPage();
    expect(await screen.findByText("No preview")).toBeInTheDocument();
    expect(screen.queryByAltText("Slide 4")).not.toBeInTheDocument();
    expect(screen.getByAltText("Slide 5")).toBeInTheDocument();
  });

  it("polls until the lecture is ready, then loads slides", async () => {
    lecture = detail({ status: "processing", progress: { done: 1, total: 2 } });
    renderPage();
    await screen.findByRole("progressbar");
    lecture = detail();
    expect(await screen.findByText("Least squares", {}, { timeout: 3000 })).toBeInTheDocument();
  });

  it("renders slides when ready", async () => {
    renderPage();
    expect(await screen.findByRole("heading", { level: 3, name: "Least squares" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Linear Regression" })).toBeInTheDocument();
    expect(screen.getByText("2 slides · 1 needs image reading")).toBeInTheDocument();
    expect(screen.getByText(/Reading them with Claude arrives in Phase 4/)).toBeInTheDocument();

    const top = screen.getByText("Top bullet").closest("li")!;
    expect(within(top).getByText("Nested bullet").closest("ul")).not.toBe(top.closest("ul"));
    expect(screen.getByText("Second top bullet").closest("ul")).toBe(top.closest("ul"));
    expect(screen.getByText("model.fit(X, y)").closest("pre")).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Feature" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "0.4" })).toBeInTheDocument();

    const img = screen.getByAltText("Slide 5");
    expect(img).toHaveAttribute("src", "/api/lectures/7/slides/5/image?size=thumb");
    expect(img).toHaveAttribute("loading", "lazy");
    expect(img.closest("a")).toHaveAttribute("href", "/api/lectures/7/slides/5/image?size=full");
    expect(img.closest("a")).toHaveAttribute("target", "_blank");
    expect(screen.getAllByText("Needs image reading")).toHaveLength(1);
    expect(screen.getByText("No text found on this slide.")).toBeInTheDocument();

    const crumbs = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(within(crumbs).getByRole("link", { name: "Biology" })).toHaveAttribute("href", "/library/subjects/1");
  });

  it("shows failure message", async () => {
    lecture = detail({ status: "failed", error: "Slide 3 could not be read." });
    renderPage();
    expect(await screen.findByText("Failed")).toBeInTheDocument();
    expect(screen.getByText("Slide 3 could not be read.")).toBeInTheDocument();
  });

  it("lists warnings", async () => {
    lecture = detail({
      warnings: [{ slide: 2, code: "odd_font", message: "Slide 2 uses an unusual font." }],
    });
    renderPage();
    const summary = await screen.findByText("Warnings (1)");
    await userEvent.setup().click(summary);
    expect(screen.getByText("Slide 2 uses an unusual font.")).toBeVisible();
  });

  it("renames lecture", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Rename lecture" }));
    const input = screen.getByRole("textbox", { name: "Lecture title" });
    await user.clear(input);
    await user.type(input, "Regression 101");
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByRole("heading", { level: 1, name: "Regression 101" })).toBeInTheDocument();
    const patch = fetchMock.mock.calls.find(([, init]) => init?.method === "PATCH")!;
    expect(JSON.parse(patch[1].body)).toEqual({ title: "Regression 101" });
  });

  it("returns focus to Rename after Cancel", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Rename lecture" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("button", { name: "Rename lecture" })).toHaveFocus();
  });

  it("returns focus to Rename after a successful Save", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Rename lecture" }));
    const input = screen.getByRole("textbox", { name: "Lecture title" });
    await user.clear(input);
    await user.type(input, "Regression 101");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByRole("heading", { level: 1, name: "Regression 101" });
    expect(screen.getByRole("button", { name: "Rename lecture" })).toHaveFocus();
  });

  it("returns focus to Delete after delete Cancel", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Delete lecture" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("button", { name: "Delete lecture" })).toHaveFocus();
  });

  it("deletes lecture and returns to subject", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Delete lecture" }));
    expect(screen.getByRole("alert")).toHaveTextContent("This can't be undone.");
    await user.click(within(screen.getByRole("alert").parentElement!).getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("Subject page")).toBeInTheDocument();
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([, init]) => init?.method === "DELETE")).toBe(true),
    );
  });

  it("unknown lecture shows not-found message", async () => {
    fetchMock.mockImplementation(async () => json(404, { error: { code: "not_found", message: "Not found." } }));
    renderPage();
    expect(await screen.findByText("This lecture doesn't exist.")).toBeInTheDocument();
  });
});

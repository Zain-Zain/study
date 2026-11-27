import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import LecturePage from "./LecturePage";
import SubjectPage from "./SubjectPage";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const subject = { id: 1, name: "Biology", created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z" };

const lecture = (over: Record<string, unknown> = {}) => ({
  id: 7,
  subject_id: 1,
  title: "Linear Regression",
  original_filename: "lr.pdf",
  page_count: 35,
  size_bytes: 1000,
  status: "ready",
  error: null,
  needs_vision_count: 0,
  progress: null,
  created_at: "2026-03-04T10:00:00Z",
  updated_at: "2026-03-04T10:00:00Z",
  ...over,
});

const pdf = () => new File(["%PDF-1.4"], "notes.pdf", { type: "application/pdf" });

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/library/subjects/1"]}>
        <Routes>
          <Route path="/library" element={<p>Library home</p>} />
          <Route path="/library/subjects/:subjectId" element={<SubjectPage />} />
          <Route path="/library/lectures/:lectureId" element={<LecturePage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const fileInput = () => document.querySelector<HTMLInputElement>('input[type="file"]')!;

describe("SubjectPage", () => {
  const fetchMock = vi.fn();
  let lectures: unknown[];
  let decks: unknown[];

  beforeEach(() => {
    lectures = [];
    decks = [];
    fetchMock.mockReset();
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
      if (url === "/api/subjects/1") return json(200, subject);
      if (url === "/api/subjects/1/decks" && !init?.method) return json(200, decks);
      if (url === "/api/subjects/1/decks" && init?.method === "POST") {
        const { name } = JSON.parse(init.body as string);
        if (name === "Dup") {
          return json(409, { error: { code: "deck_exists", message: "You already have a deck called 'Dup' in this subject." } });
        }
        decks = [...decks, { id: 3, subject_id: 1, name, counts: { draft: 0, approved: 0, rejected: 0 } }];
        return json(201, decks[decks.length - 1]);
      }
      if (url === "/api/subjects/1/lectures" && !init?.method) return json(200, lectures);
      throw new Error(`unexpected ${init?.method ?? "GET"} ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  const uploadCalls = () => fetchMock.mock.calls.filter(([, init]) => init?.method === "POST");

  it("lists lectures with status and slide count", async () => {
    lectures = [
      lecture(),
      lecture({ id: 8, title: "Classification", page_count: 60, status: "queued" }),
    ];
    renderPage();
    const link = await screen.findByRole("link", { name: "Linear Regression" });
    expect(link).toHaveAttribute("href", "/library/lectures/7");
    const row = link.closest("li")!;
    expect(within(row).getByText("35 slides")).toBeInTheDocument();
    expect(within(row).getByText("Ready")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Biology" })).toBeInTheDocument();
    const second = screen.getByRole("link", { name: "Classification" }).closest("li")!;
    expect(within(second).getByText("Waiting to start")).toBeInTheDocument();
  });

  it("says '1 slide' for a single-page lecture", async () => {
    lectures = [lecture({ page_count: 1 })];
    renderPage();
    const row = (await screen.findByRole("link", { name: "Linear Regression" })).closest("li")!;
    expect(within(row).getByText("1 slide")).toBeInTheDocument();
  });

  it("shows empty state", async () => {
    renderPage();
    expect(
      await screen.findByText("No lectures yet. Upload a lecture PDF to get started."),
    ).toBeInTheDocument();
  });

  it("uploads a PDF as FormData and refreshes", async () => {
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
      if (url === "/api/subjects/1") return json(200, subject);
      if (url === "/api/subjects/1/decks") return json(200, []);
      if (url === "/api/subjects/1/lectures" && init?.method === "POST") {
        lectures = [lecture({ status: "queued" })];
        return json(201, { ...lecture({ status: "queued" }), reused: false });
      }
      if (url === "/api/subjects/1/lectures") return json(200, lectures);
      throw new Error(`unexpected ${url}`);
    });
    const user = userEvent.setup();
    renderPage();
    await screen.findByText(/No lectures yet/);
    await user.upload(fileInput(), pdf());

    expect(await screen.findByRole("link", { name: "Linear Regression" })).toBeInTheDocument();
    const [url, init] = uploadCalls()[0];
    expect(url).toBe("/api/subjects/1/lectures");
    expect(init.body).toBeInstanceOf(FormData);
    expect((init.body as FormData).get("file")).toBeInstanceOf(File);
    expect(new Headers(init.headers).has("Content-Type")).toBe(false);
  });

  it("rejects a non-PDF and a 30 MB file without a request", async () => {
    const user = userEvent.setup({ applyAccept: false });
    renderPage();
    await screen.findByText(/No lectures yet/);

    await user.upload(fileInput(), new File(["hello"], "notes.txt", { type: "text/plain" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose a PDF file.");

    const big = pdf();
    Object.defineProperty(big, "size", { value: 30 * 1024 * 1024 });
    await user.upload(fileInput(), big);
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("PDFs can be at most 25 MB."),
    );
    expect(uploadCalls()).toHaveLength(0);
  });

  it("shows server error message", async () => {
    const message = "This PDF is password-protected. Remove the password and upload it again.";
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
      if (url === "/api/subjects/1") return json(200, subject);
      if (url === "/api/subjects/1/decks") return json(200, []);
      if (init?.method === "POST") return json(422, { error: { code: "encrypted_pdf", message } });
      return json(200, []);
    });
    const user = userEvent.setup();
    renderPage();
    await screen.findByText(/No lectures yet/);
    await user.upload(fileInput(), pdf());
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
  });

  it("navigates to existing lecture when reused", async () => {
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
      if (url === "/api/subjects/1") return json(200, subject);
      if (url === "/api/subjects/1/decks") return json(200, []);
      if (url === "/api/subjects/1/lectures" && init?.method === "POST") {
        return json(200, { ...lecture(), reused: true });
      }
      if (url === "/api/subjects/1/lectures") return json(200, []);
      if (url === "/api/lectures/7") return json(200, { ...lecture(), warnings: [] });
      if (url === "/api/lectures/7/slides") return json(200, []);
      throw new Error(`unexpected ${url}`);
    });
    const user = userEvent.setup();
    renderPage();
    await screen.findByText(/No lectures yet/);
    await user.upload(fileInput(), pdf());
    expect(
      await screen.findByText("You'd already uploaded this PDF, so here's the existing lecture."),
    ).toBeInTheDocument();
    expect(await screen.findByRole("heading", { level: 1, name: "Linear Regression" })).toBeInTheDocument();
  });

  it("lists decks and creates a new one", async () => {
    decks = [{ id: 2, subject_id: 1, name: "Midterm", counts: { draft: 4, approved: 12, rejected: 1 } }];
    const user = userEvent.setup();
    renderPage();
    const link = await screen.findByRole("link", { name: "Midterm" });
    expect(link).toHaveAttribute("href", "/library/decks/2");
    expect(within(link.closest("li")!).getByText("12 approved · 4 drafts")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Decks" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "New deck" }));
    await user.type(screen.getByRole("textbox", { name: "Deck name" }), "Finals");
    await user.click(screen.getByRole("button", { name: "Create" }));
    expect(await screen.findByRole("link", { name: "Finals" })).toHaveAttribute("href", "/library/decks/3");
  });

  it("uses the singular for one draft", async () => {
    decks = [{ id: 2, subject_id: 1, name: "Midterm", counts: { draft: 1, approved: 12, rejected: 1 } }];
    renderPage();
    expect(await screen.findByText("12 approved · 1 draft")).toBeInTheDocument();
  });

  it("returns focus to New deck after cancel and create", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "New deck" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "New deck" })).toHaveFocus());
    await user.click(screen.getByRole("button", { name: "New deck" }));
    await user.type(screen.getByRole("textbox", { name: "Deck name" }), "Finals");
    await user.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "New deck" })).toHaveFocus());
  });

  it("shows a duplicate deck name error", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "New deck" }));
    await user.type(screen.getByRole("textbox", { name: "Deck name" }), "Dup");
    await user.click(screen.getByRole("button", { name: "Create" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("You already have a deck called 'Dup'");
  });

  it("unknown subject shows not-found message", async () => {
    fetchMock.mockImplementation(async () =>
      json(404, { error: { code: "not_found", message: "Not found." } }),
    );
    renderPage();
    expect(await screen.findByText("This subject doesn't exist.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Library/ })).toHaveAttribute("href", "/library");
  });
});

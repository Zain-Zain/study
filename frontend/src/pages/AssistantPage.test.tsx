import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AnswerText } from "../components/assistant/AnswerText";
import AssistantPage from "./AssistantPage";

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const src = { n: 1, lecture_id: 7, lecture_title: "Cells", slide: 3 };
const ev = (name: string, data: unknown) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;

function stream(chunks: string[], hold?: Promise<void>, tail: string[] = []) {
  return new Response(
    new ReadableStream({
      async start(c) {
        const enc = new TextEncoder();
        for (const x of chunks) c.enqueue(enc.encode(x));
        if (hold) await hold;
        for (const x of tail) c.enqueue(enc.encode(x));
        c.close();
      },
    }),
    { status: 200, headers: { "Content-Type": "text/event-stream" } },
  );
}

let convos: { id: number; title: string; subject_id: null; lecture_id: null; created_at: string }[];
let messages: unknown[];
let messageResponse: () => Response;
const fetchMock = vi.fn();

function renderPage(path = "/assistant") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="assistant/:conversationId?" element={<AssistantPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  convos = [];
  messages = [];
  messageResponse = () => stream([]);
  fetchMock.mockReset();
  fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    if (url === "/api/ai/status") return json(200, { configured: true, model: "m" });
    if (url === "/api/subjects") return json(200, []);
    if (url === "/api/assistant/conversations" && method === "POST") {
      const c = { id: 1, title: "q", subject_id: null, lecture_id: null, created_at: "x" };
      convos = [c];
      return json(201, c);
    }
    if (url === "/api/assistant/conversations") return json(200, convos);
    if (url.endsWith("/messages")) {
      const r = messageResponse();
      if (r.ok) {
        messages = [
          { id: 1, role: "user", content: "what?", citations: [], created_at: "x" },
          { id: 2, role: "assistant", content: "Stored [S1] answer", citations: [src], created_at: "x" },
        ];
      }
      return r;
    }
    if (/conversations\/\d+$/.test(url) && method === "DELETE") {
      convos = [];
      return new Response(null, { status: 204 });
    }
    if (/conversations\/\d+$/.test(url)) return json(200, { ...convos[0], messages });
    return json(404, { error: { code: "nf", message: "nf" } });
  });
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

async function ask(user: ReturnType<typeof userEvent.setup>, q = "what?") {
  const box = await screen.findByRole("textbox", { name: "Your question" });
  await user.type(box, q);
  return box;
}

describe("AssistantPage", () => {
  it("streams deltas in order, links citations and drops removed ones", async () => {
    let release!: () => void;
    const hold = new Promise<void>((r) => (release = r));
    messageResponse = () =>
      stream(
        [
          ev("sources", { sources: [src] }),
          ev("delta", { text: "Mitochondria [S1] make " }),
          ev("delta", { text: "energy [S2]." }),
        ],
        hold,
        [ev("done", { message_id: 2, citations: [src], removed: [2] })],
      );
    const user = userEvent.setup();
    renderPage();
    await ask(user);
    await user.click(screen.getByRole("button", { name: "Send" }));
    const link = await screen.findByRole("link", { name: "Cells, slide 3" });
    expect(link).toHaveAttribute("href", "/library/lectures/7#slide-3");
    await waitFor(() =>
      expect(screen.getByText(/make/, { selector: "p" })).toHaveTextContent("Mitochondria S3 make energy."),
    );
    expect(screen.queryByText(/\[S2\]/)).not.toBeInTheDocument();
    release();
    expect(await screen.findByText(/Stored/)).toBeInTheDocument();
  });

  it("disables send while streaming", async () => {
    let release!: () => void;
    const hold = new Promise<void>((r) => (release = r));
    messageResponse = () => stream([ev("delta", { text: "partial" })], hold);
    const user = userEvent.setup();
    renderPage();
    const box = await ask(user);
    await user.click(screen.getByRole("button", { name: "Send" }));
    await screen.findByText("partial");
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    expect(box).toHaveAttribute("readonly");
    expect(box).toHaveAttribute("aria-busy", "true");
    release();
    await waitFor(() => expect(box).toHaveFocus());
  });

  it("sends on Enter but not Shift+Enter", async () => {
    const user = userEvent.setup();
    renderPage();
    await ask(user);
    await user.keyboard("{Shift>}{Enter}{/Shift}");
    expect(fetchMock.mock.calls.some(([u]) => String(u).endsWith("/messages"))).toBe(false);
    expect(screen.getByRole("textbox")).toHaveValue("what?\n");
    await user.keyboard("{Enter}");
    await waitFor(() => expect(fetchMock.mock.calls.some(([u]) => String(u).endsWith("/messages"))).toBe(true));
  });

  it("shows the budget message with a usage link on 402", async () => {
    messageResponse = () => json(402, { error: { code: "budget_reached", message: "Monthly budget reached." } });
    const user = userEvent.setup();
    renderPage();
    await ask(user);
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Monthly budget reached.");
    expect(screen.getByRole("link", { name: "See usage" })).toHaveAttribute("href", "/usage");
    expect(screen.getByRole("textbox", { name: "Your question" })).toHaveValue("what?");
  });

  it("leaves plain [0] as text", () => {
    render(
      <MemoryRouter>
        <AnswerText text="Use arr[0] and [S1]" citations={[src]} />
      </MemoryRouter>,
    );
    expect(screen.getByText(/arr\[0\]/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Cells, slide 3" })).toBeInTheDocument();
  });

  it("deletes a conversation after confirming", async () => {
    convos = [{ id: 1, title: "Old chat", subject_id: null, lecture_id: null, created_at: "x" }];
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: "Delete Old chat" }));
    await user.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.queryByText("Old chat")).not.toBeInTheDocument());
    expect(fetchMock).toHaveBeenCalledWith("/api/assistant/conversations/1", expect.objectContaining({ method: "DELETE" }));
  });
});

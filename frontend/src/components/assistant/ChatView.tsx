import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { apiStream, ApiError } from "../../services/api";
import { useAiStatus } from "../../services/ai";
import { useAllLectures, useConversation, useCreateConversation } from "../../services/assistant";
import type { Citation } from "../../types/api";
import { Button } from "../ui/Button";
import { EmptyState } from "../ui/EmptyState";
import { ErrorNotice } from "../ui/ErrorNotice";
import { Spinner } from "../ui/Spinner";
import { AnswerText } from "./AnswerText";

const NOT_CONFIGURED =
  "Asking questions needs an Anthropic API key. Add ANTHROPIC_API_KEY to backend/.env and restart the backend.";

interface Pending {
  conversationId: number;
  question: string;
  answer: string;
  sources: Citation[];
  base: number;
}

export function ChatView({ conversationId }: { conversationId: number | undefined }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const ai = useAiStatus();
  const detail = useConversation(conversationId);
  const create = useCreateConversation();
  const groups = useAllLectures();
  const [scope, setScope] = useState("all");
  const [text, setText] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [announce, setAnnounce] = useState("");
  const abort = useRef<AbortController | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const streaming = pending !== null;

  useEffect(() => () => abort.current?.abort(), []);

  async function send() {
    const question = text.trim();
    if (!question || streaming) return;
    setError(null);
    setAnnounce("");
    setText("");
    const controller = new AbortController();
    abort.current = controller;
    let id = conversationId;
    let started = false;
    try {
      if (id === undefined) {
        const [kind, value] = scope.split(":");
        const made = await create.mutateAsync({
          title: question.slice(0, 60),
          ...(kind === "s" ? { subject_id: Number(value) } : kind === "l" ? { lecture_id: Number(value) } : {}),
        });
        id = made.id;
        void client.invalidateQueries({ queryKey: ["conversations"] });
        navigate(`/assistant/${id}`);
      }
      const state: Pending = { conversationId: id, question, answer: "", sources: [], base: detail.data?.messages.length ?? 0 };
      setPending(state);
      for await (const { event, data } of apiStream(
        `/assistant/conversations/${id}/messages`,
        { content: question },
        controller.signal,
      )) {
        started = true;
        const d = data as Record<string, unknown>;
        if (event === "sources") state.sources = d.sources as Citation[];
        else if (event === "delta") state.answer += d.text as string;
        else if (event === "error") throw new ApiError(200, d.code as string, d.message as string);
        else if (event === "done") {
          // The stored text is the source of truth, so refetch it before dropping the stream.
          await client.invalidateQueries({ queryKey: ["conversation", id] });
          setAnnounce(state.answer.replace(/\s*\[S\d+\]/g, ""));
          break;
        }
        setPending({ ...state });
      }
    } catch (e) {
      if (controller.signal.aborted) return;
      setError(e);
      if (!started) setText(question); // the ask failed before any answer: keep what they typed
      if (id !== undefined) void client.invalidateQueries({ queryKey: ["conversation", id] });
    }
    setPending(null);
    input.current?.focus();
  }

  const shown = pending && pending.conversationId === conversationId ? pending : null;
  // While streaming, hide the refetched copy of the answer so it does not show twice.
  const messages = (detail.data?.messages ?? []).slice(0, shown ? shown.base : undefined);
  const ready = ai.data?.configured === true;

  return (
    <section aria-label="Chat" className="flex min-w-0 flex-col gap-4">
      {ai.data && !ai.data.configured ? <p className="rounded-sm border border-line bg-paper-2 px-4 py-3 text-sm">{NOT_CONFIGURED}</p> : null}
      {detail.isPending && conversationId !== undefined ? <Spinner label="Loading chat" /> : null}
      {detail.isError ? <ErrorNotice error={detail.error} /> : null}
      {conversationId === undefined && !shown ? (
        <>
          <EmptyState title="Ask about your lectures" body="Answers come from your slides, with links to where they were found." />
          <label className="flex flex-col gap-1 text-xs font-medium text-ink-muted">
            Search in
            <select
              className="min-h-8 max-w-sm rounded-sm border border-line bg-paper px-2 text-sm"
              value={scope}
              onChange={(e) => setScope(e.target.value)}
            >
              <option value="all">All lectures</option>
              {groups.map((g) => (
                <optgroup key={g.subject.id} label={g.subject.name}>
                  <option value={`s:${g.subject.id}`}>All of {g.subject.name}</option>
                  {g.lectures.map((l) => (
                    <option key={l.id} value={`l:${l.id}`}>
                      {l.title}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </label>
        </>
      ) : null}

      <ul className="space-y-4">
        {messages.map((m) => (
          <li key={m.id} className={m.role === "user" ? "ml-auto max-w-prose rounded-sm bg-paper-2 px-3 py-2 text-sm" : "text-sm"}>
            {m.role === "user" ? m.content : <AnswerText text={m.content} citations={m.citations} />}
          </li>
        ))}
        {shown ? (
          <>
            <li className="ml-auto max-w-prose rounded-sm bg-paper-2 px-3 py-2 text-sm">{shown.question}</li>
            <li className="text-sm">
              {shown.answer ? <AnswerText text={shown.answer} citations={shown.sources} /> : <Spinner label="Searching your slides" />}
            </li>
          </>
        ) : null}
      </ul>

      <div aria-live="polite" className="sr-only">
        {announce}
      </div>
      {error ? (
        <div className="space-y-2">
          <ErrorNotice error={error} />
          {error instanceof ApiError && error.code === "budget_reached" ? (
            <Link to="/usage" className="text-sm text-accent underline">
              See usage
            </Link>
          ) : null}
        </div>
      ) : null}

      <form
        className="flex items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void send();
        }}
      >
        <label className="flex-1 text-xs font-medium text-ink-muted">
          Your question
          <textarea
            rows={2}
            maxLength={2000}
            value={text}
            ref={input}
            readOnly={streaming}
            aria-busy={streaming}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                void send();
              }
            }}
            className="mt-1 block w-full rounded-sm border border-line bg-paper px-2 py-1.5 text-sm text-ink"
          />
        </label>
        <Button type="submit" variant="primary" disabled={streaming || !ready || !text.trim()}>
          Send
        </Button>
      </form>
    </section>
  );
}

import { Plus } from "lucide-react";
import { useEffect, useRef, useState, type RefObject } from "react";
import { Link } from "react-router";
import { formatInterval } from "../../lib/interval";
import { plural } from "../../lib/plural";
import { useApproveSupported, useCards, useCreateCard, useUpdateCard } from "../../services/decks";
import type { Card, CardStatus, Deck } from "../../types/api";
import { Button } from "../ui/Button";
import { EmptyState } from "../ui/EmptyState";
import { ErrorNotice } from "../ui/ErrorNotice";
import { fieldMessage } from "../ui/fieldMessage";
import { Spinner } from "../ui/Spinner";
import { CardEditor } from "./CardEditor";
import { CardView } from "./CardView";

function dueLabel(card: Card) {
  if (!card.due_at) return "New";
  const endOfToday = new Date();
  endOfToday.setHours(23, 59, 59, 999);
  const due = new Date(card.due_at);
  return due <= endOfToday ? "Due today" : `Due ${due.toLocaleDateString(undefined, { day: "numeric", month: "short" })}`;
}

const EMPTY: Record<CardStatus, string> = {
  draft: "No drafts. Generate cards from a lecture page.",
  approved: "No approved cards yet. Approve some drafts to see them here.",
  rejected: "No rejected cards.",
};

function isTyping(target: EventTarget | null) {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

export function CardList({ deck, status, tabsRef }: { deck: Deck; status: CardStatus; tabsRef: RefObject<HTMLDivElement | null> }) {
  const cards = useCards(deck.id, status);
  const update = useUpdateCard(deck.id);
  const create = useCreateCard(deck.id);
  const approveAll = useApproveSupported(deck.id);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [notice, setNotice] = useState<{ text: string; n: number } | null>(null);
  const announce = (text: string) => setNotice((prev) => ({ text, n: (prev?.n ?? 0) + 1 }));
  const refocusNew = useRef(false);
  const focusId = useRef<number | null>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const newBtn = useRef<HTMLButtonElement>(null);

  const list: Card[] = cards.data ?? [];
  const supportedDrafts = list.filter((c) => c.support === "supported").length;
  const busy = editingId !== null || adding || confirming;

  useEffect(() => {
    if (focusId.current === null || editingId !== null) return;
    const target =
      focusId.current === -1
        ? tabsRef.current
        : listRef.current?.querySelector<HTMLElement>(`[data-card-id="${focusId.current}"]`);
    target?.focus();
    focusId.current = null;
  }, [editingId, list.length, tabsRef]);

  useEffect(() => {
    if (adding || !refocusNew.current) return;
    newBtn.current?.focus();
    refocusNew.current = false;
  }, [adding]);

  function setStatus(card: Card, next: CardStatus) {
    if (card.status === next) return;
    const index = list.findIndex((c) => c.id === card.id);
    const neighbour = list[index + 1] ?? list[index - 1] ?? null;
    if (update.isPending) return;
    const verb = next === "approved" ? "Approved" : next === "rejected" ? "Rejected" : "Moved to drafts";
    update.mutate(
      { id: card.id, status: next },
      {
        onSuccess: () => {
          setSelectedId(neighbour?.id ?? null);
          focusId.current = neighbour?.id ?? -1;
          announce(`${verb}. ${plural(list.length - 1, "card", "cards")} left.`);
        },
      },
    );
  }

  function startEdit(card: Card) {
    update.reset();
    setEditingId(card.id);
  }

  function stopEdit(card: Card) {
    setEditingId(null);
    focusId.current = card.id;
    update.reset();
  }

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey || event.repeat || isTyping(event.target) || busy) return;
      if (update.isPending) return;
      const index = list.findIndex((c) => c.id === selectedId);
      const current = index >= 0 ? list[index] : undefined;
      if (event.key === "j" || event.key === "k") {
        if (list.length === 0) return;
        const next = index < 0 ? 0 : Math.min(list.length - 1, Math.max(0, index + (event.key === "j" ? 1 : -1)));
        setSelectedId(list[next].id);
        listRef.current?.querySelector<HTMLElement>(`[data-card-id="${list[next].id}"]`)?.focus();
      } else if (current && event.key === "a") {
        setStatus(current, "approved");
      } else if (current && event.key === "r") {
        setStatus(current, "rejected");
      } else if (current && event.key === "e") {
        event.preventDefault();
        startEdit(current);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  function closeAdd() {
    refocusNew.current = true;
    setAdding(false);
    create.reset();
  }

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {adding ? null : (
          <Button ref={newBtn} onClick={() => setAdding(true)}>
            <Plus aria-hidden className="size-4" />
            New card
          </Button>
        )}
        {status === "draft" && supportedDrafts > 0 && !confirming ? (
          <Button variant="primary" onClick={() => setConfirming(true)}>
            Approve all supported drafts
          </Button>
        ) : null}
      </div>

      {confirming ? (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-line bg-paper-2 px-4 py-2.5">
          <p role="alert" className="text-sm">
            Approve {plural(supportedDrafts, "supported draft", "supported drafts")}? Weak ones stay as drafts.
            {approveAll.error ? <span className="mt-1 block text-danger">{fieldMessage(approveAll.error)}</span> : null}
          </p>
          <div className="flex gap-2">
            <Button
              variant="primary"
              disabled={approveAll.isPending}
              onClick={() =>
                approveAll.mutate(undefined, {
                  onSuccess: ({ approved }) => {
                    setConfirming(false);
                    announce(`Approved ${plural(approved, "card", "cards")}.`);
                  },
                })
              }
            >
              Confirm
            </Button>
            <Button
              autoFocus
              disabled={approveAll.isPending}
              onClick={() => {
                setConfirming(false);
                approveAll.reset();
              }}
            >
              Cancel
            </Button>
          </div>
        </div>
      ) : null}

      {adding ? (
        <div className="mb-4 rounded-lg border border-line bg-paper-2 px-4 py-3">
          <CardEditor
            submitLabel="Add card"
            pending={create.isPending}
            error={create.error}
            onEdit={() => create.reset()}
            onCancel={closeAdd}
            onSubmit={(values) =>
              create.mutate(values, {
                onSuccess: () => {
                  announce("Card added to Approved.");
                  closeAdd();
                },
              })
            }
          />
        </div>
      ) : null}

      <div role="status" className="text-sm text-ink-muted">
        {notice ? <span key={notice.n}>{notice.text}</span> : null}
      </div>

      {update.error && editingId === null ? (
        <div className="mb-3">
          <ErrorNotice error={update.error} />
        </div>
      ) : null}
      {cards.isPending ? <Spinner label="Loading cards" /> : null}
      {cards.isError ? <ErrorNotice error={cards.error} /> : null}
      {cards.data && list.length === 0 && !adding ? (
        <EmptyState
          title={EMPTY[status]}
          action={
            status === "draft" ? (
              <Link to={`/library/subjects/${deck.subject_id}`} className="link text-sm">
                Go to subject
              </Link>
            ) : undefined
          }
        />
      ) : null}
      {list.length > 0 ? (
        <>
          <p className="mb-2 text-xs text-ink-muted tabular-nums">Keys: j/k move · a approve · r reject · e edit</p>
          <ul ref={listRef} className="space-y-3">
            {list.map((card) => (
              <li
                key={card.id}
                data-card-id={card.id}
                tabIndex={-1}
                aria-current={card.id === selectedId ? "true" : undefined}
                onClick={() => setSelectedId(card.id)}
                className={`rounded-sm border bg-paper px-4 py-3 outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                  card.id === selectedId ? "border-accent ring-2 ring-accent" : "border-line"
                }`}
              >
                {editingId === card.id ? (
                  <CardEditor
                    initial={{ type: card.type, front: card.front, back: card.back }}
                    submitLabel="Save"
                    pending={update.isPending}
                    error={update.error}
                    onEdit={() => update.reset()}
                    onCancel={() => stopEdit(card)}
                    onSubmit={(values) => update.mutate({ id: card.id, ...values }, { onSuccess: () => stopEdit(card) })}
                  />
                ) : (
                  <>
                    <CardView card={card} />
                    {card.status === "approved" ? (
                      <p className="mt-2 text-xs text-ink-muted tabular-nums">
                        {dueLabel(card)}
                        {card.due_at ? ` · every ${formatInterval(card.interval_days)}` : ""}
                      </p>
                    ) : null}
                    <div className="mt-3 flex flex-wrap gap-2">
                      {card.status !== "approved" ? (
                        <Button variant={card.status === "draft" ? "primary" : "secondary"} onClick={() => setStatus(card, "approved")}>
                          Approve
                        </Button>
                      ) : null}
                      {card.status !== "rejected" ? (
                        <Button onClick={() => setStatus(card, "rejected")}>Reject</Button>
                      ) : null}
                      {card.status === "rejected" ? (
                        <Button onClick={() => setStatus(card, "draft")}>Back to drafts</Button>
                      ) : null}
                      <Button variant="ghost" onClick={() => startEdit(card)}>
                        Edit
                      </Button>
                    </div>
                  </>
                )}
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </>
  );
}

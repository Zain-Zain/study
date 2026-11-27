import { Pencil, Plus, Trash2 } from "lucide-react";
import { useEffect, useRef, useState, type RefObject } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { CardEditor } from "../components/cards/CardEditor";
import { CardView } from "../components/cards/CardView";
import { Breadcrumb } from "../components/layout/Breadcrumb";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { fieldMessage } from "../components/ui/fieldMessage";
import { NameForm } from "../components/ui/NameForm";
import { Spinner } from "../components/ui/Spinner";
import { plural } from "../lib/plural";
import { ApiError } from "../services/api";
import {
  useApproveSupported,
  useCards,
  useCreateCard,
  useDeck,
  useDeleteDeck,
  useRenameDeck,
  useUpdateCard,
} from "../services/decks";
import { useSubject } from "../services/lectures";
import type { Card, CardStatus, Deck } from "../types/api";

const TABS: { status: CardStatus; label: string }[] = [
  { status: "draft", label: "Drafts" },
  { status: "approved", label: "Approved" },
  { status: "rejected", label: "Rejected" },
];

const EMPTY: Record<CardStatus, string> = {
  draft: "No drafts. Generate cards from a lecture page.",
  approved: "No approved cards yet. Approve some drafts to see them here.",
  rejected: "No rejected cards.",
};

function DeckTitle({ deck }: { deck: Deck }) {
  const navigate = useNavigate();
  const [mode, setMode] = useState<"view" | "rename" | "delete">("view");
  const rename = useRenameDeck();
  const remove = useDeleteDeck();
  const renameBtn = useRef<HTMLButtonElement>(null);
  const deleteBtn = useRef<HTMLButtonElement>(null);
  const returnFocusTo = useRef<"rename" | "delete" | null>(null);

  useEffect(() => {
    if (mode !== "view" || !returnFocusTo.current) return;
    (returnFocusTo.current === "delete" ? deleteBtn : renameBtn).current?.focus();
    returnFocusTo.current = null;
  }, [mode]);

  function back() {
    if (mode !== "view") returnFocusTo.current = mode;
    setMode("view");
    rename.reset();
    remove.reset();
  }

  if (mode === "rename") {
    return (
      <NameForm
        label="Deck name"
        maxLength={120}
        submitLabel="Save"
        initial={deck.name}
        pending={rename.isPending}
        error={rename.error}
        onEdit={() => rename.reset()}
        onCancel={back}
        onSubmit={(name) =>
          name === deck.name ? back() : rename.mutate({ id: deck.id, name }, { onSuccess: back })
        }
      />
    );
  }

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="min-w-0 break-words font-serif text-2xl font-semibold tracking-tight">{deck.name}</h1>
        <div className="flex shrink-0 gap-1">
          <Button ref={renameBtn} variant="ghost" aria-label="Rename deck" onClick={() => setMode("rename")} className="!px-2">
            <Pencil aria-hidden className="size-4" />
          </Button>
          <Button ref={deleteBtn} variant="ghost" aria-label="Delete deck" onClick={() => setMode("delete")} className="!px-2">
            <Trash2 aria-hidden className="size-4" />
          </Button>
        </div>
      </div>
      {mode === "delete" ? (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-sm bg-paper-2 px-4 py-2.5">
          <p role="alert" className="text-sm">
            Delete '{deck.name}' and all its cards? This can't be undone.
            {remove.error ? <span className="mt-1 block text-danger">{fieldMessage(remove.error)}</span> : null}
          </p>
          <div className="flex gap-2">
            <Button
              variant="danger"
              disabled={remove.isPending}
              onClick={() =>
                remove.mutate(
                  { id: deck.id, subjectId: deck.subject_id },
                  { onSuccess: () => navigate(`/library/subjects/${deck.subject_id}`) },
                )
              }
            >
              Delete
            </Button>
            <Button autoFocus disabled={remove.isPending} onClick={back}>
              Cancel
            </Button>
          </div>
        </div>
      ) : null}
    </>
  );
}

function isTyping(target: EventTarget | null) {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

function CardList({ deck, status, tabsRef }: { deck: Deck; status: CardStatus; tabsRef: RefObject<HTMLDivElement | null> }) {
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
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-sm bg-paper-2 px-4 py-2.5">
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
        <div className="mb-4 rounded-sm border border-line bg-paper-2 px-4 py-3">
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
              <Link to={`/library/subjects/${deck.subject_id}`} className="text-sm text-accent underline">
                Go to subject
              </Link>
            ) : undefined
          }
        />
      ) : null}
      {list.length > 0 ? (
        <>
          <p className="mb-2 font-mono text-xs text-ink-muted">Keys: j/k move · a approve · r reject · e edit</p>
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

export default function DeckPage() {
  const deckId = Number(useParams().deckId);
  const deck = useDeck(deckId);
  const subject = useSubject(deck.data?.subject_id);
  const [status, setStatus] = useState<CardStatus>("draft");
  const tabsRef = useRef<HTMLDivElement>(null);

  if (deck.error instanceof ApiError && deck.error.status === 404) {
    return (
      <p className="text-sm">
        This deck doesn't exist.{" "}
        <Link to="/library" className="text-accent underline">
          Back to Library
        </Link>
      </p>
    );
  }
  if (deck.isError) return <ErrorNotice error={deck.error} />;
  if (deck.isPending) return <Spinner label="Loading deck" />;

  const items: { label: string; to?: string }[] = [{ label: "Library", to: "/library" }];
  if (subject.data) items.push({ label: subject.data.name, to: `/library/subjects/${subject.data.id}` });
  items.push({ label: deck.data.name });

  return (
    <>
      <Breadcrumb items={items} />
      <div className="mb-6 border-b border-line pb-3">
        <DeckTitle deck={deck.data} />
      </div>

      <div ref={tabsRef} tabIndex={-1} role="tablist" aria-label="Card status" className="mb-4 flex gap-1 border-b border-line outline-none">
        {TABS.map((tab) => (
          <button
            key={tab.status}
            type="button"
            role="tab"
            aria-selected={status === tab.status}
            onClick={() => setStatus(tab.status)}
            className={`-mb-px border-b-2 px-3 py-1.5 text-sm font-medium ${
              status === tab.status ? "border-accent text-ink" : "border-transparent text-ink-muted hover:text-ink"
            }`}
          >
            {tab.label} ({deck.data.counts[tab.status]})
          </button>
        ))}
      </div>

      <div role="tabpanel" aria-label={TABS.find((t) => t.status === status)?.label}>
        <CardList key={status} deck={deck.data} status={status} tabsRef={tabsRef} />
      </div>
    </>
  );
}

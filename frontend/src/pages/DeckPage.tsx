import { Pencil, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { CardList } from "../components/cards/CardList";
import { Breadcrumb } from "../components/layout/Breadcrumb";
import { Button } from "../components/ui/Button";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { fieldMessage } from "../components/ui/fieldMessage";
import { NameForm } from "../components/ui/NameForm";
import { Spinner } from "../components/ui/Spinner";
import { ApiError } from "../services/api";
import { useDeck, useDeleteDeck, useRenameDeck } from "../services/decks";
import { useSubject } from "../services/lectures";
import type { CardStatus, Deck } from "../types/api";

const TABS: { status: CardStatus; label: string }[] = [
  { status: "draft", label: "Drafts" },
  { status: "approved", label: "Approved" },
  { status: "rejected", label: "Rejected" },
];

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

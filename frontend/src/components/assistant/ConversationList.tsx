import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { fieldMessage } from "../ui/fieldMessage";
import { Button } from "../ui/Button";
import { ErrorNotice } from "../ui/ErrorNotice";
import { Spinner } from "../ui/Spinner";
import { useConversations, useDeleteConversation } from "../../services/assistant";
import type { Conversation } from "../../types/api";

function Row({ conversation, current, onDeleted }: { conversation: Conversation; current: boolean; onDeleted: () => void }) {
  const [confirming, setConfirming] = useState(false);
  const remove = useDeleteConversation();
  const title = conversation.title || "Untitled chat";

  if (confirming) {
    return (
      <li className="bg-paper-2 px-3 py-2">
        <p role="alert" className="text-sm">
          Delete '{title}'? This can't be undone.
          {remove.error ? <span className="mt-1 block text-danger">{fieldMessage(remove.error)}</span> : null}
        </p>
        <div className="mt-2 flex gap-2">
          <Button
            variant="danger"
            disabled={remove.isPending}
            onClick={() =>
              remove.mutateAsync(conversation.id).then(
                () => onDeleted(),
                () => {},
              )
            }
          >
            Delete
          </Button>
          <Button autoFocus disabled={remove.isPending} onClick={() => setConfirming(false)}>
            Cancel
          </Button>
        </div>
      </li>
    );
  }
  return (
    <li className="flex items-center justify-between gap-2 px-3 py-1.5">
      <Link
        to={`/assistant/${conversation.id}`}
        aria-current={current ? "page" : undefined}
        className={`min-w-0 break-words text-sm underline-offset-3 decoration-line-strong hover:underline ${current ? "font-semibold" : ""}`}
      >
        {title}
      </Link>
      <Button variant="ghost" aria-label={`Delete ${title}`} onClick={() => setConfirming(true)} className="!px-2">
        <Trash2 aria-hidden className="size-4" />
      </Button>
    </li>
  );
}

export function ConversationList({ currentId, onDeleted }: { currentId: number | undefined; onDeleted: (id: number) => void }) {
  const list = useConversations();
  return (
    <nav aria-label="Conversations" className="space-y-3">
      <Link
        to="/assistant"
        className="inline-flex min-h-8 items-center gap-1.5 rounded-sm border border-line bg-surface px-3 text-sm font-medium shadow-xs transition-colors hover:border-line-strong hover:bg-hover"
      >
        <Plus aria-hidden className="size-4" />
        New chat
      </Link>
      {list.isPending ? <Spinner label="Loading chats" /> : null}
      {list.isError ? <ErrorNotice error={list.error} /> : null}
      {list.data && list.data.length > 0 ? (
        <ul className="divide-y divide-line panel">
          {list.data.map((c) => (
            <Row key={c.id} conversation={c} current={c.id === currentId} onDeleted={() => onDeleted(c.id)} />
          ))}
        </ul>
      ) : null}
    </nav>
  );
}

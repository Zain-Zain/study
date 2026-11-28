import { Pencil, Plus, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { Button } from "../components/ui/Button";
import { fieldMessage } from "../components/ui/fieldMessage";
import { NameForm } from "../components/ui/NameForm";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { Spinner } from "../components/ui/Spinner";
import {
  useCreateSubject,
  useDeleteSubject,
  useRenameSubject,
  useSubjects,
} from "../services/subjects";
import type { Subject } from "../types/api";
import { PageHeader } from "./PageHeader";

function SubjectRow({
  subject,
  neighborId,
  onDeleted,
}: {
  subject: Subject;
  neighborId: number | null;
  onDeleted: (neighborId: number | null) => void;
}) {
  const [mode, setMode] = useState<"view" | "rename" | "delete">("view");
  const rename = useRenameSubject();
  const remove = useDeleteSubject();
  const renameBtn = useRef<HTMLButtonElement>(null);
  const deleteBtn = useRef<HTMLButtonElement>(null);
  const returnFocusTo = useRef<"rename" | "delete" | null>(null);

  useEffect(() => {
    if (mode !== "view" || !returnFocusTo.current) return;
    (returnFocusTo.current === "delete" ? deleteBtn : renameBtn).current?.focus();
    returnFocusTo.current = null;
  }, [mode]);

  function backToView(from: "rename" | "delete") {
    returnFocusTo.current = from;
    setMode("view");
    rename.reset();
    remove.reset();
  }

  function confirmDelete() {
    remove.mutateAsync(subject.id).then(
      () => onDeleted(neighborId),
      () => {},
    );
  }

  if (mode === "rename") {
    return (
      <li className="px-4 py-2.5">
        <NameForm
          label="Subject name"
          maxLength={120}
          submitLabel="Save"
          initial={subject.name}
          pending={rename.isPending}
          error={rename.error}
          onEdit={() => rename.reset()}
          onCancel={() => backToView("rename")}
          onSubmit={(name) =>
            name === subject.name
              ? backToView("rename")
              : rename.mutate({ id: subject.id, name }, { onSuccess: () => backToView("rename") })
          }
        />
      </li>
    );
  }

  if (mode === "delete") {
    return (
      <li className="flex flex-wrap items-center justify-between gap-3 bg-paper-2 px-4 py-2.5">
        <p role="alert" className="text-sm">
          Delete '{subject.name}'? This can't be undone.
          {remove.error ? <span className="mt-1 block text-danger">{fieldMessage(remove.error)}</span> : null}
        </p>
        <div className="flex gap-2">
          <Button variant="danger" disabled={remove.isPending} onClick={confirmDelete}>
            Delete
          </Button>
          <Button autoFocus disabled={remove.isPending} onClick={() => backToView("delete")}>
            Cancel
          </Button>
        </div>
      </li>
    );
  }

  return (
    <li className="flex items-center justify-between gap-3 px-4 py-2.5">
      <Link
        to={`/library/subjects/${subject.id}`}
        className="min-w-0 break-words font-medium underline-offset-3 decoration-line-strong hover:underline"
      >
        {subject.name}
      </Link>
      <div className="flex shrink-0 gap-1">
        <Button
          ref={renameBtn}
          data-rename-id={subject.id}
          variant="ghost"
          aria-label={`Rename ${subject.name}`}
          onClick={() => setMode("rename")}
          className="!px-2"
        >
          <Pencil aria-hidden className="size-4" />
        </Button>
        <Button ref={deleteBtn} variant="ghost" aria-label={`Delete ${subject.name}`} onClick={() => setMode("delete")} className="!px-2">
          <Trash2 aria-hidden className="size-4" />
        </Button>
      </div>
    </li>
  );
}

export default function LibraryPage() {
  const subjects = useSubjects();
  const create = useCreateSubject();
  const [adding, setAdding] = useState(false);
  const [focusRequest, setFocusRequest] = useState<{ id: number | null } | null>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const newBtn = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!focusRequest) return;
    const target =
      focusRequest.id === null
        ? newBtn.current
        : listRef.current?.querySelector<HTMLElement>(`[data-rename-id="${focusRequest.id}"]`);
    if (!target) return;
    target.focus();
    setFocusRequest(null);
  }, [focusRequest, adding, subjects.data]);

  function closeForm() {
    setAdding(false);
    create.reset();
    setFocusRequest({ id: null });
  }

  const newButton = (
    <Button ref={newBtn} variant="primary" onClick={() => setAdding(true)}>
      <Plus aria-hidden className="size-4" />
      New subject
    </Button>
  );

  return (
    <>
      <PageHeader title="Library" description="Each subject holds its lectures and decks.">{adding ? null : newButton}</PageHeader>

      {adding ? (
        <div className="mb-5 rounded-lg border border-line bg-paper-2 px-4 py-3">
          <NameForm
            label="Subject name"
            maxLength={120}
            submitLabel="Create"
            pending={create.isPending}
            error={create.error}
            onEdit={() => create.reset()}
            onCancel={closeForm}
            onSubmit={(name) => create.mutate(name, { onSuccess: closeForm })}
          />
        </div>
      ) : null}

      {subjects.isPending ? <Spinner label="Loading subjects" /> : null}
      {subjects.isError ? <ErrorNotice error={subjects.error} /> : null}
      {subjects.data && subjects.data.length === 0 && !adding ? (
        <EmptyState
          title="No subjects yet"
          body="Create one to start organising your lectures."
        />
      ) : null}
      {subjects.data && subjects.data.length > 0 ? (
        <ul ref={listRef} className="divide-y divide-line panel">
          {subjects.data.map((subject, i, all) => (
            <SubjectRow
              key={subject.id}
              subject={subject}
              neighborId={(all[i + 1] ?? all[i - 1])?.id ?? null}
              onDeleted={(id) => setFocusRequest({ id })}
            />
          ))}
        </ul>
      ) : null}
    </>
  );
}

import { Pencil, Plus, Trash2 } from "lucide-react";
import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { Spinner } from "../components/ui/Spinner";
import { ApiError } from "../services/api";
import {
  useCreateSubject,
  useDeleteSubject,
  useRenameSubject,
  useSubjects,
} from "../services/subjects";
import type { Subject } from "../types/api";
import { PageHeader } from "./PageHeader";

function fieldMessage(error: unknown): string | null {
  if (!error) return null;
  if (error instanceof ApiError) return error.fields?.name ?? error.message;
  return "Something went wrong. Try again.";
}

interface NameFormProps {
  label: string;
  submitLabel: string;
  initial?: string;
  pending: boolean;
  error: unknown;
  onSubmit: (name: string) => void;
  onCancel: () => void;
  onEdit: () => void;
}

function NameForm({ label, submitLabel, initial = "", pending, error, onSubmit, onCancel, onEdit }: NameFormProps) {
  const [value, setValue] = useState(initial);
  const errorId = useId();
  const message = fieldMessage(error);

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const name = value.trim();
    if (name) onSubmit(name);
  }
  function handleKeyDown(event: KeyboardEvent) {
    if (event.key === "Escape") onCancel();
  }

  return (
    <form onSubmit={handleSubmit} onKeyDown={handleKeyDown} className="w-full">
      <div className="flex flex-wrap items-center gap-2">
        <input
          autoFocus
          aria-label={label}
          aria-invalid={message ? true : undefined}
          aria-describedby={message ? errorId : undefined}
          value={value}
          maxLength={120}
          readOnly={pending}
          aria-busy={pending || undefined}
          onChange={(e) => {
            setValue(e.target.value);
            onEdit();
          }}
          className="min-w-0 flex-1 rounded-sm border border-line bg-paper px-2.5 py-1.5 text-sm aria-invalid:border-danger"
        />
        <Button type="submit" variant="primary" disabled={pending || !value.trim()}>
          {submitLabel}
        </Button>
        <Button onClick={onCancel} disabled={pending}>
          Cancel
        </Button>
      </div>
      {message ? (
        <p id={errorId} role="alert" className="mt-1.5 text-sm text-danger">
          {message}
        </p>
      ) : null}
    </form>
  );
}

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
      <span className="min-w-0 break-words font-medium">{subject.name}</span>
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
      <PageHeader title="Library">{adding ? null : newButton}</PageHeader>

      {adding ? (
        <div className="mb-5 rounded-sm border border-line bg-paper-2 px-4 py-3">
          <NameForm
            label="Subject name"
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
        <ul ref={listRef} className="divide-y divide-line rounded-sm border border-line">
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

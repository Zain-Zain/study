import { useId, useState, type FormEvent, type KeyboardEvent } from "react";
import { ApiError } from "../../services/api";
import type { CardInput, CardType } from "../../types/api";
import { Button } from "../ui/Button";

interface CardEditorProps {
  initial?: CardInput;
  submitLabel: string;
  pending: boolean;
  error: unknown;
  onSubmit: (values: CardInput) => void;
  onCancel: () => void;
  onEdit: () => void;
}

const field = "mt-1 w-full rounded-sm border border-line bg-paper px-2.5 py-1.5 font-serif text-base aria-invalid:border-danger";

export function CardEditor({ initial, submitLabel, pending, error, onSubmit, onCancel, onEdit }: CardEditorProps) {
  const [type, setType] = useState<CardType>(initial?.type ?? "qa");
  const [front, setFront] = useState(initial?.front ?? "");
  const [back, setBack] = useState(initial?.back ?? "");
  const frontErr = useId();
  const backErr = useId();

  const api = error instanceof ApiError ? error : null;
  const frontMessage = api ? (api.fields?.front ?? (api.code === "invalid_cloze" ? api.message : null)) : null;
  const backMessage = api?.fields?.back ?? null;
  const otherMessage = error && !frontMessage && !backMessage ? (api?.message ?? "Something went wrong. Try again.") : null;

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (front.trim()) onSubmit({ type, front, back });
  }
  function handleKeyDown(event: KeyboardEvent) {
    if (event.key === "Escape") {
      event.stopPropagation();
      onCancel();
    }
  }

  return (
    <form onSubmit={handleSubmit} onKeyDown={handleKeyDown} className="space-y-3">
      <label className="block text-sm font-medium">
        Type
        <select
          value={type}
          disabled={pending}
          onChange={(e) => {
            setType(e.target.value as CardType);
            onEdit();
          }}
          className="mt-1 block rounded-sm border border-line bg-paper px-2.5 py-1.5 text-sm font-normal"
        >
          <option value="qa">Question and answer</option>
          <option value="cloze">Cloze</option>
        </select>
      </label>
      <div>
        <label className="block text-sm font-medium">
          Front
          <textarea
            autoFocus
            rows={3}
            maxLength={2000}
            value={front}
            readOnly={pending}
            aria-invalid={frontMessage ? true : undefined}
            aria-describedby={frontMessage ? frontErr : undefined}
            onChange={(e) => {
              setFront(e.target.value);
              onEdit();
            }}
            className={field}
          />
        </label>
        {type === "cloze" ? (
          <p className="mt-1 text-xs text-ink-muted">Hide words with {"{{c1::this}}"}. Use one or two hidden parts.</p>
        ) : null}
        {frontMessage ? (
          <p id={frontErr} role="alert" className="mt-1 text-sm text-danger">
            {frontMessage}
          </p>
        ) : null}
      </div>
      <div>
        <label className="block text-sm font-medium">
          Back
          <textarea
            rows={3}
            maxLength={4000}
            value={back}
            readOnly={pending}
            aria-invalid={backMessage ? true : undefined}
            aria-describedby={backMessage ? backErr : undefined}
            onChange={(e) => {
              setBack(e.target.value);
              onEdit();
            }}
            className={field}
          />
        </label>
        {backMessage ? (
          <p id={backErr} role="alert" className="mt-1 text-sm text-danger">
            {backMessage}
          </p>
        ) : null}
      </div>
      {otherMessage ? (
        <p role="alert" className="text-sm text-danger">
          {otherMessage}
        </p>
      ) : null}
      <div className="flex gap-2">
        <Button type="submit" variant="primary" disabled={pending || !front.trim()}>
          {submitLabel}
        </Button>
        <Button onClick={onCancel} disabled={pending}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

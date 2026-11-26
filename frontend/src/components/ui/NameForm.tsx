import { useId, useState, type FormEvent, type KeyboardEvent } from "react";
import { fieldMessage } from "./fieldMessage";
import { Button } from "./Button";

interface NameFormProps {
  label: string;
  submitLabel: string;
  initial?: string;
  maxLength: number;
  pending: boolean;
  error: unknown;
  onSubmit: (name: string) => void;
  onCancel: () => void;
  onEdit: () => void;
}

export function NameForm({ label, submitLabel, initial = "", maxLength, pending, error, onSubmit, onCancel, onEdit }: NameFormProps) {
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
          maxLength={maxLength}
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

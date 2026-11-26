import type { ReactNode } from "react";

export function EmptyState({ title, body, action }: { title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="rounded-sm border border-dashed border-line px-5 py-8">
      <p className="font-serif text-lg font-semibold">{title}</p>
      {body ? <p className="mt-1 max-w-prose text-sm text-ink-muted">{body}</p> : null}
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}

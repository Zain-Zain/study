import type { ReactNode } from "react";

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-6 flex items-end justify-between gap-4 border-b border-line pb-3">
      <h1 className="font-serif text-2xl font-semibold tracking-tight">{title}</h1>
      {children}
    </div>
  );
}

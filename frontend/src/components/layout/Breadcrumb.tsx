import { ChevronRight } from "lucide-react";
import { Link } from "react-router";

export function Breadcrumb({ items }: { items: { label: string; to?: string }[] }) {
  return (
    <nav aria-label="Breadcrumb" className="mb-3 text-sm text-ink-muted">
      <ol className="flex flex-wrap items-center gap-1">
        {items.map(({ label, to }, i) => (
          <li key={i} className="flex items-center gap-1">
            {i > 0 ? <ChevronRight aria-hidden className="size-3.5 text-ink-faint" /> : null}
            {to ? (
              <Link to={to} className="transition-colors hover:text-ink">
                {label}
              </Link>
            ) : (
              <span aria-current="page">{label}</span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}

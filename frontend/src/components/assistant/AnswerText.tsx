import { Link } from "react-router";
import type { Citation } from "../../types/api";

/** Renders [S<n>] as slide chips. Numbers that are not real sources are dropped. */
export function AnswerText({ text, citations }: { text: string; citations: Citation[] }) {
  const byN = new Map(citations.map((c) => [c.n, c]));
  return (
    <div className="space-y-2">
      {text
        .split(/\n{2,}/)
        .filter((p) => p.trim())
        .map((para, i) => (
          <p key={i} className="whitespace-pre-wrap break-words">
            {para.split(/(\s?\[S\d+\])/).map((part, j) => {
              const m = /^\s?\[S(\d+)\]$/.exec(part);
              if (!m) return part;
              const c = byN.get(Number(m[1]));
              if (!c) return null;
              return (
                <span key={j}>
                {" "}
                <Link
                  to={`/library/lectures/${c.lecture_id}#slide-${c.slide}`}
                  aria-label={`${c.lecture_title}, slide ${c.slide}`}
                  className="rounded-xs border border-line bg-paper-2 px-1.5 py-0.5 text-xs font-medium text-ink-muted tabular-nums transition-colors hover:border-line-strong hover:text-ink"
                >
                  S{c.slide}
                </Link>
                </span>
              );
            })}
            {para.includes("(general knowledge)") ? (
              <span className="ml-2 text-xs text-ink-muted">General knowledge</span>
            ) : null}
          </p>
        ))}
    </div>
  );
}

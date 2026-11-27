import type { ReactNode } from "react";
import type { Card } from "../../types/api";
import { SlideChips } from "./SlideChips";

const CLOZE = /\{\{c\d+::([\s\S]*?)\}\}/g;

/** With `hidden`, each cloze span shows as a blank until the answer is revealed. */
export function ClozeText({ text, hidden = false }: { text: string; hidden?: boolean }) {
  const parts: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(CLOZE)) {
    if (match.index > last) parts.push(text.slice(last, match.index));
    parts.push(
      hidden ? (
        <span key={match.index} className="rounded-xs bg-paper-2 px-0.5 text-ink-muted">
          […]
        </span>
      ) : (
        <mark key={match.index} className="rounded-xs bg-accent/15 px-0.5 text-ink">
          {match[1]}
        </mark>
      ),
    );
    last = match.index + match[0].length;
  }
  if (last < text.length) parts.push(text.slice(last));
  return <>{parts}</>;
}

export function CardView({ card }: { card: Card }) {
  return (
    <div className="min-w-0">
      <p className="whitespace-pre-wrap break-words font-serif text-base font-semibold">
        {card.type === "cloze" ? <ClozeText text={card.front} /> : card.front}
      </p>
      {card.back ? (
        <p className="mt-1.5 whitespace-pre-wrap break-words font-serif text-base text-ink-muted">{card.back}</p>
      ) : null}
      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-ink-muted">
        {card.support === "weak" ? (
          <span className="rounded-xs border border-danger/40 px-1.5 py-0.5 font-medium text-danger">
            Weak support
          </span>
        ) : null}
        <SlideChips lectureId={card.lecture_id} slides={card.source_slides} />
        {card.origin === "user" ? (
          <span>Written by you</span>
        ) : (
          <span>{card.lecture_title ?? "lecture deleted"}</span>
        )}
      </div>
    </div>
  );
}

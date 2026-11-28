import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { ClozeText } from "../cards/CardView";
import { SlideChips } from "../cards/SlideChips";
import { Button } from "../ui/Button";
import { EmptyState } from "../ui/EmptyState";
import { ErrorNotice } from "../ui/ErrorNotice";
import { Spinner } from "../ui/Spinner";
import { ApiError } from "../../services/api";
import { useReview, useStudyQueue, useUndoReview } from "../../services/study";
import type { StudyQueue } from "../../types/api";
import { RatingBar } from "./RatingBar";

/** Text fields keep their keys; buttons and links don't. */
function isTyping(target: EventTarget | null) {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable || target.tagName === "TEXTAREA" || target.tagName === "SELECT") return true;
  if (target instanceof HTMLInputElement) return !["radio", "checkbox", "button", "submit"].includes(target.type);
  return false;
}

const linkClass =
  "inline-flex min-h-8 items-center rounded-sm border border-line bg-surface px-3 text-sm font-medium shadow-xs transition-colors hover:border-line-strong hover:bg-hover";

export function StudySession({ deckId }: { deckId?: number }) {
  const queue = useStudyQueue(deckId);
  if (queue.isError) return <ErrorNotice error={queue.error} />;
  if (queue.isPending || queue.isFetching) return <Spinner label="Loading cards" />;
  // Keyed on the fetch time so "Study more" starts a clean run on the fresh snapshot.
  return <Run key={queue.dataUpdatedAt} queue={queue.data} onMore={() => void queue.refetch()} />;
}

function Run({ queue, onMore }: { queue: StudyQueue; onMore: () => void }) {
  const review = useReview();
  const undo = useUndoReview();
  const [index, setIndex] = useState(0);
  const [revealed, setRevealed] = useState(false);
  const [counts, setCounts] = useState([0, 0, 0, 0, 0, 0]);
  const [last, setLast] = useState<{ reviewId: number; index: number; rating: number } | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [notice, setNotice] = useState("");
  const front = useRef<HTMLParagraphElement>(null);
  const summary = useRef<HTMLDivElement>(null);
  const shownAt = useRef(0);
  const busy = useRef(false);
  // The index being rated: busy clears before the re-render, so this blocks a second POST for the same card.
  const rated = useRef(-1);

  const cards = queue.cards;
  const card = cards[index];
  const done = index >= cards.length;
  const reviewed = counts.reduce((a, b) => a + b, 0);

  useEffect(() => {
    shownAt.current = Date.now();
    if (card) front.current?.focus();
  }, [index, card]);
  useEffect(() => {
    if (done && cards.length > 0) summary.current?.focus();
  }, [done, cards.length]);

  function reveal() {
    if (!card || revealed) return;
    setRevealed(true);
    setNotice("Answer shown.");
    // The button unmounts; keep focus on the card.
    front.current?.focus();
  }

  function rate(rating: number) {
    if (!card || !revealed || busy.current || rated.current === index) return;
    busy.current = true;
    rated.current = index;
    setError(null);
    setNotice("");
    review.mutate(
      { cardId: card.id, rating, responseMs: Math.max(0, Date.now() - shownAt.current) },
      {
        onSuccess: (res) => {
          setCounts((c) => c.map((n, i) => (i === rating ? n + 1 : n)));
          setLast({ reviewId: res.review_id, index, rating });
          setRevealed(false);
          setIndex(index + 1);
        },
        onError: (err) => {
          setError(err);
          rated.current = -1;
          // A card that is gone or not approved can't be rated; skip it.
          if (err instanceof ApiError && (err.status === 404 || err.status === 409)) {
            setRevealed(false);
            setIndex(index + 1);
          }
          // The mouse-clicked rating button may have lost focus; the effects refocus on skip.
          (front.current ?? summary.current)?.focus();
        },
        onSettled: () => {
          busy.current = false;
        },
      },
    );
  }

  function undoLast() {
    if (!last || busy.current) return;
    busy.current = true;
    setError(null);
    const target = last;
    undo.mutate(target.reviewId, {
      onSuccess: () => {
        setCounts((c) => c.map((n, i) => (i === target.rating ? n - 1 : n)));
        setLast(null);
        rated.current = -1;
        setRevealed(false);
        setIndex(target.index);
        setNotice("Undone.");
      },
      onError: (err) => {
        setError(err);
        if (err instanceof ApiError && (err.status === 404 || err.status === 409)) setLast(null);
        // The Undo button may unmount; keep focus in the session.
        (front.current ?? summary.current)?.focus();
      },
      onSettled: () => {
        busy.current = false;
      },
    });
  }

  const onKey = (e: KeyboardEvent) => {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
    if (isTyping(e.target) || e.repeat) return;
    if (e.key === "u") undoLast();
    else if (!card) return;
    else if (e.key === " ") {
      // A focused button already activates itself on Space.
      if (e.target instanceof HTMLElement && ["BUTTON", "A"].includes(e.target.tagName)) return;
      e.preventDefault();
      reveal();
    } else if (/^[0-5]$/.test(e.key)) rate(Number(e.key));
  };
  // Re-subscribed every render so the handler always sees the current card.
  useEffect(() => {
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const live = (
    <p aria-live="polite" className="sr-only">
      {notice}
    </p>
  );
  const alert = error ? (
    <div className="mt-3">
      <ErrorNotice error={error} />
    </div>
  ) : null;
  const undoButton = last ? (
    <Button variant="ghost" onClick={undoLast} disabled={undo.isPending}>
      Undo
    </Button>
  ) : null;

  if (cards.length === 0) {
    const capped = queue.new_limit > 0 && queue.new_done_today >= queue.new_limit;
    return (
      <EmptyState
        title="Nothing to study right now."
        body={
          capped
            ? `You've reached today's new-card limit (${queue.new_limit}). Change it in Settings.`
            : undefined
        }
        action={
          <div className="flex gap-2">
            {capped ? (
              <Link to="/settings" className={linkClass}>
                Settings
              </Link>
            ) : null}
            <Link to="/" className={linkClass}>
              Back to dashboard
            </Link>
          </div>
        }
      />
    );
  }

  if (done) {
    const [a, b, c, d, e, f] = counts;
    return (
      <>
        {live}
        <div ref={summary} tabIndex={-1} className="max-w-2xl panel px-6 py-8 outline-none sm:px-10">
          <p className="text-xl font-semibold">
            Session done. {reviewed} {reviewed === 1 ? "card" : "cards"} reviewed.
          </p>
          <p className="mt-1 text-sm text-ink-muted tabular-nums">
            Again {a + b + c} · Hard {d} · Good {e} · Easy {f}
          </p>
        </div>
        {alert}
        <div className="mt-4 flex gap-2">
          <Button variant="primary" onClick={onMore}>
            Study more
          </Button>
          {undoButton}
          <Link to="/" className={linkClass}>
            Back to dashboard
          </Link>
        </div>
      </>
    );
  }

  const cloze = card.type === "cloze";
  return (
    <>
      {live}
      <div className="flex max-w-2xl items-center justify-between text-sm text-ink-muted">
        <p className="tabular-nums">
          <span>
            Card {index + 1} of {cards.length}
          </span>{" "}
          <span>· {card.deck_name}</span>
        </p>
        {undoButton}
      </div>
      <div aria-hidden className="mt-3 h-0.5 max-w-2xl overflow-hidden rounded-full bg-line">
        <div className="h-full bg-ink-muted transition-[width] duration-300" style={{ width: `${(index / cards.length) * 100}%` }} />
      </div>
      <div className="mt-4 flex min-h-56 max-w-2xl flex-col justify-center panel px-6 py-8 sm:px-10">
        <p
          ref={front}
          tabIndex={-1}
          className="whitespace-pre-wrap break-words text-xl leading-snug font-semibold tracking-tight outline-none"
        >
          {cloze ? <ClozeText text={card.front} hidden={!revealed} /> : card.front}
        </p>
        {revealed ? (
          <div className="mt-6 border-t border-line pt-5">
            {card.back ? (
              <p className="whitespace-pre-wrap break-words text-base leading-relaxed text-ink-muted">{card.back}</p>
            ) : null}
            <div className="mt-2">
              <SlideChips lectureId={card.lecture_id} slides={card.source_slides} />
            </div>
          </div>
        ) : null}
      </div>
      {alert}
      <div className="mt-4 max-w-2xl">
        {revealed ? (
          <RatingBar previews={card.previews} disabled={review.isPending} onRate={rate} />
        ) : (
          <Button variant="primary" onClick={reveal}>
            Show answer
          </Button>
        )}
        <p className="mt-2 text-xs text-ink-muted">
          {revealed ? "Press 0 to 5 to rate, u to undo." : "Press Space to show the answer."}
        </p>
      </div>
    </>
  );
}

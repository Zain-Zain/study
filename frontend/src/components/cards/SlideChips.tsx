import { Link } from "react-router";

const chip = "rounded-xs border border-line bg-paper-2 px-1.5 py-0.5 text-xs font-medium tabular-nums";

export function SlideChips({ lectureId, slides }: { lectureId: number | null; slides: number[] }) {
  if (slides.length === 0) return null;
  return (
    <ul aria-label="Source slides" className="flex flex-wrap gap-1">
      {slides.map((n) => (
        <li key={n}>
          {lectureId === null ? (
            <span aria-label={`Slide ${n}`} className={`${chip} text-ink-muted`}>
              S{n}
            </span>
          ) : (
            <Link
              to={`/library/lectures/${lectureId}#slide-${n}`}
              aria-label={`Slide ${n}`}
              className={`${chip} text-ink-muted transition-colors hover:border-line-strong hover:text-ink`}
            >
              S{n}
            </Link>
          )}
        </li>
      ))}
    </ul>
  );
}

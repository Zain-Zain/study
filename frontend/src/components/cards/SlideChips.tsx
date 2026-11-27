import { Link } from "react-router";

const chip = "rounded-xs border border-line bg-paper px-1.5 py-0.5 font-mono text-xs";

export function SlideChips({ lectureId, slides }: { lectureId: number | null; slides: number[] }) {
  if (slides.length === 0) return null;
  return (
    <ul aria-label="Source slides" className="flex flex-wrap gap-1">
      {slides.map((n) => (
        <li key={n}>
          {lectureId === null ? (
            <span className={`${chip} text-ink-muted`}>S{n}</span>
          ) : (
            <Link
              to={`/library/lectures/${lectureId}#slide-${n}`}
              className={`${chip} text-accent hover:bg-paper-2 hover:underline`}
            >
              S{n}
            </Link>
          )}
        </li>
      ))}
    </ul>
  );
}

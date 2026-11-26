import type { Lecture } from "../../types/api";

export function LectureStatus({ lecture }: { lecture: Pick<Lecture, "status" | "progress" | "error"> }) {
  const { status, progress, error } = lecture;

  if (status === "queued") return <span className="text-sm text-ink-muted">Waiting to start</span>;
  if (status === "ready") return <span className="text-sm font-medium text-accent">Ready</span>;
  if (status === "failed") {
    return (
      <span className="text-sm">
        <span className="font-medium text-danger">Failed</span>
        {error ? <span className="mt-0.5 block text-ink-muted">{error}</span> : null}
      </span>
    );
  }
  if (!progress) return <span className="text-sm text-ink-muted">Starting…</span>;

  const { done, total } = progress;
  return (
    <span className="block w-full max-w-60 text-sm text-ink-muted">
      <span
        role="progressbar"
        aria-label="Reading progress"
        aria-valuemin={0}
        aria-valuenow={done}
        aria-valuemax={total}
        className="block h-1.5 overflow-hidden rounded-sm bg-line"
      >
        <span
          className="block h-full bg-accent"
          style={{ width: `${total > 0 ? Math.min(100, (done / total) * 100) : 0}%` }}
        />
      </span>
      <span className="mt-1 block">
        Reading slide {done} of {total}
      </span>
    </span>
  );
}

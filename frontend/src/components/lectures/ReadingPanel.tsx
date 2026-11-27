import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { formatUsd } from "../../lib/money";
import { plural } from "../../lib/plural";
import { isJobActive, useReading, useStartReading } from "../../services/ai";
import { Button } from "../ui/Button";
import { ErrorNotice } from "../ui/ErrorNotice";

export function ReadingPanel({ lectureId }: { lectureId: number }) {
  const client = useQueryClient();
  const reading = useReading(lectureId);
  const start = useStartReading(lectureId);
  const [confirming, setConfirming] = useState(false);
  const readBtn = useRef<HTMLButtonElement>(null);
  const refocus = useRef(false);
  const status = useRef<HTMLDivElement>(null);

  const data = reading.data;
  const active = isJobActive(data);

  useEffect(() => {
    if (!confirming && refocus.current) {
      refocus.current = false;
      readBtn.current?.focus();
    }
  }, [confirming]);

  const wasActive = useRef(false);
  useEffect(() => {
    if (wasActive.current && !active) {
      void client.invalidateQueries({ queryKey: ["slides", lectureId] });
      void client.invalidateQueries({ queryKey: ["lecture", lectureId] });
      void client.invalidateQueries({ queryKey: ["ai-status"] });
    }
    wasActive.current = active;
  }, [active, client, lectureId]);

  if (reading.isError && !data) return <ErrorNotice error={reading.error} />;
  if (!data || (data.flagged === 0 && !data.job)) return null;

  const { job, unread, flagged, budget } = data;
  const unreadLabel = plural(unread, "slide", "slides");
  const failed = job?.status === "failed";

  function close(returnFocus: boolean) {
    refocus.current = returnFocus;
    setConfirming(false);
  }

  function confirm() {
    start.mutate();
    status.current?.focus(); // the Confirm button is about to go away
    close(false);
  }

  let body;
  if (active && job) {
    const { done, total } = job.progress;
    body = (
      <div className="max-w-60">
        <div
          role="progressbar"
          aria-label="Slide reading progress"
          aria-valuemin={0}
          aria-valuenow={done}
          aria-valuemax={total}
          className="h-1.5 overflow-hidden rounded-sm bg-line"
        >
          <div
            className="h-full bg-accent"
            style={{ width: `${total > 0 ? Math.min(100, (done / total) * 100) : 0}%` }}
          />
        </div>
        <p className="mt-1 text-sm text-ink-muted">
          Reading slide {done} of {total}
        </p>
      </div>
    );
  } else if (unread > 0 && !data.configured) {
    body = (
      <p className="text-sm">
        Reading image slides needs an Anthropic API key. Add ANTHROPIC_API_KEY to backend/.env and restart the
        backend.
      </p>
    );
  } else if (unread > 0) {
    body = (
      <p className="text-sm">
        {unread === 1 ? "1 slide is mostly images." : `${unread} slides are mostly images.`} Claude can read them for
        about {formatUsd(data.estimated_cost_usd)}.
      </p>
    );
  } else if (flagged > 0) {
    body = <p className="text-sm">All {flagged} image slides have been read by Claude.</p>;
  }

  const canRead = unread > 0 && data.configured && !active;
  // Starting the job checks the worst case, so that is what must fit in what's left.
  const tooBig = canRead && Number(data.worst_case_cost_usd) > Number(budget.remaining_usd);

  return (
    <section aria-label="Slide reading" className="mb-4 rounded-sm border border-line bg-paper-2 px-4 py-3">
      <div ref={status} tabIndex={-1} aria-live="polite" className="outline-none focus-visible:ring-2 focus-visible:ring-accent">
        {body}
      </div>
      {tooBig ? (
        <p id="reading-too-big" className="mt-2 text-sm text-danger">
          Reading these slides could cost up to {formatUsd(data.worst_case_cost_usd)}, more than the{" "}
          {formatUsd(budget.remaining_usd)} left this month.
        </p>
      ) : null}
      {failed && job?.error ? (
        <div role="alert" className="mt-2 rounded-sm border border-danger/40 bg-paper px-3 py-2 text-sm text-danger">
          {job.error}
        </div>
      ) : null}
      {start.isError ? (
        <div className="mt-2">
          <ErrorNotice error={start.error} />
        </div>
      ) : null}
      {canRead && !confirming ? (
        <Button
          ref={readBtn}
          variant="primary"
          className="mt-3"
          disabled={start.isPending || tooBig}
          aria-describedby={tooBig ? "reading-too-big" : undefined}
          onClick={() => {
            start.reset();
            setConfirming(true);
          }}
        >
          Read {unreadLabel}
        </Button>
      ) : null}
      {canRead && confirming ? (
        <div
          className="mt-3 flex flex-wrap items-center justify-between gap-3"
          onKeyDown={(e) => {
            if (e.key === "Escape") close(true);
          }}
        >
          <p className="text-sm">
            Read {unreadLabel} for about {formatUsd(data.estimated_cost_usd)}? You have{" "}
            {formatUsd(budget.remaining_usd)} of {formatUsd(budget.cap_usd)} left this month.
          </p>
          <div className="flex gap-2">
            <Button variant="primary" disabled={start.isPending || tooBig} onClick={confirm}>
              Confirm
            </Button>
            <Button autoFocus onClick={() => close(true)}>
              Cancel
            </Button>
          </div>
        </div>
      ) : null}
    </section>
  );
}

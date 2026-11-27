import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { formatUsd } from "../../lib/money";
import { plural } from "../../lib/plural";
import { isJobActive, useAiStatus, useReading } from "../../services/ai";
import { useDecks } from "../../services/decks";
import {
  isGenerationActive,
  useEstimate,
  useStartGeneration,
  type GenerationParams,
} from "../../services/generation";
import type { GenerationEstimate, GenerationJob, GenerationKind } from "../../types/api";
import { overBudget, tooBigMessage } from "../ai/budget";
import { CostConfirm } from "../ai/CostConfirm";
import { Button } from "../ui/Button";
import { ErrorNotice } from "../ui/ErrorNotice";

const NOT_CONFIGURED =
  "Making study material needs an Anthropic API key. Add ANTHROPIC_API_KEY to backend/.env and restart the backend.";

const selectClass = "min-h-8 rounded-sm border border-line bg-paper px-2 text-sm";

interface BlockProps {
  heading: string;
  kind: GenerationKind;
  lectureId: number;
  params: GenerationParams;
  /** What goes in the POST body. */
  body: () => Record<string, unknown>;
  /** The confirm question, without the money. */
  question: string;
  buttonLabel: string;
  options?: ReactNode;
  /** Wording for a finished job. */
  done: (job: GenerationJob) => ReactNode;
  /** Set when something else stops the button, such as a deck that hasn't loaded. */
  blocked?: boolean;
  anyActive: boolean;
  onEstimate: (kind: GenerationKind, job: GenerationJob | null | undefined) => void;
}

function Block({
  heading,
  kind,
  lectureId,
  params,
  body,
  question,
  buttonLabel,
  options,
  done,
  blocked = false,
  anyActive,
  onEstimate,
}: BlockProps) {
  const client = useQueryClient();
  const estimate = useEstimate(lectureId, kind, params, true);
  const start = useStartGeneration(lectureId, kind, params);
  const [confirming, setConfirming] = useState(false);
  const status = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const refocus = useRef(false);

  const data: GenerationEstimate | undefined = estimate.data;
  // Showing the last answer while a new one loads; its numbers belong to other settings.
  const stale = estimate.isPlaceholderData;
  const job = data?.job ?? null;
  const active = isGenerationActive(job);

  useEffect(() => {
    onEstimate(kind, job);
  }, [kind, job, onEstimate]);

  useEffect(() => {
    if (!confirming && refocus.current) {
      refocus.current = false;
      button.current?.focus();
    }
  }, [confirming]);

  // When this kind's job finishes, whatever it made should show up everywhere.
  const wasActive = useRef(false);
  useEffect(() => {
    if (wasActive.current && !active) {
      const keys: unknown[][] = [
        ["slides", lectureId],
        ["summary", lectureId],
        ["generate", lectureId],
        ["decks"],
        ["deck"],
        ["cards"],
        ["quizzes"],
        ["ai-status"],
      ];
      for (const queryKey of keys) void client.invalidateQueries({ queryKey });
    }
    wasActive.current = active;
  }, [active, client, lectureId]);

  function close(returnFocus: boolean) {
    refocus.current = returnFocus;
    setConfirming(false);
  }

  let line: ReactNode = null;
  let tooBig = false;
  if (data) {
    tooBig = overBudget(data.worst_case_cost_usd, data.budget.remaining_usd);
    if (stale) line = "Working out the cost…";
    else
      line =
        data.groups > 0 && data.cached_groups === data.groups
          ? "Already made, so it's free to run again."
          : `About ${formatUsd(data.estimated_cost_usd)} · up to ${formatUsd(data.worst_case_cost_usd)}`;
  }

  let statusText: ReactNode = null;
  if (active && job) {
    const { done: n, total } = job.progress;
    statusText = total > 0 ? `Generating… part ${Math.min(n + 1, total)} of ${total}` : "Generating…";
  } else if (job?.status === "done") {
    const skipped = job.result?.skipped_groups ?? 0;
    statusText = (
      <>
        {done(job)}
        {skipped > 0 ? ` Claude skipped ${plural(skipped, "part", "parts")} of the lecture.` : ""}
      </>
    );
  }

  const failed = job?.status === "failed";
  const partial = failed && kind === "cards" ? (job?.result?.added ?? 0) : 0;
  const idPrefix = `gen-${kind}`;

  return (
    <div className="border-t border-line pt-3 first:border-t-0 first:pt-0">
      <h3 className="font-serif text-base font-semibold">{heading}</h3>
      {options ? <div className="mt-2 flex flex-wrap items-end gap-3">{options}</div> : null}
      {line ? <p className="mt-2 text-sm text-ink-muted">{line}</p> : null}
      {estimate.isError && !data ? (
        <div className="mt-2">
          <ErrorNotice error={estimate.error} />
        </div>
      ) : null}
      <div
        ref={status}
        tabIndex={-1}
        aria-live="polite"
        className="mt-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        {statusText}
        {active && job ? (
          <div
            role="progressbar"
            aria-label={`${heading} progress`}
            aria-valuemin={0}
            aria-valuenow={job.progress.done}
            aria-valuemax={job.progress.total}
            className="mt-1 h-1.5 max-w-60 overflow-hidden rounded-sm bg-line"
          >
            <div
              className="h-full bg-accent"
              style={{
                width: `${job.progress.total > 0 ? Math.min(100, (job.progress.done / job.progress.total) * 100) : 0}%`,
              }}
            />
          </div>
        ) : null}
      </div>
      {failed && job?.error ? (
        <div role="alert" className="mt-2 rounded-sm border border-danger/40 bg-paper px-3 py-2 text-sm text-danger">
          {job.error}
          {partial > 0 ? ` ${plural(partial, "card was", "cards were")} added before it stopped.` : ""}
        </div>
      ) : null}
      {start.isError ? (
        <div className="mt-2">
          <ErrorNotice error={start.error} />
        </div>
      ) : null}
      {tooBig && data ? (
        <p id={`${idPrefix}-too-big`} className="mt-2 text-sm text-danger">
          {tooBigMessage(data.worst_case_cost_usd, data.budget.remaining_usd)}
        </p>
      ) : null}
      {data && !confirming ? (
        <Button
          ref={button}
          variant="primary"
          className="mt-3"
          disabled={anyActive || start.isPending || tooBig || blocked || stale}
          aria-describedby={tooBig ? `${idPrefix}-too-big` : undefined}
          onClick={() => {
            start.reset();
            setConfirming(true);
          }}
        >
          {buttonLabel}
        </Button>
      ) : null}
      {data && confirming ? (
        <CostConfirm
          message={
            stale
              ? `${question}? Working out the cost…`
              : `${question} for about ${formatUsd(data.estimated_cost_usd)}? You have ${formatUsd(data.budget.remaining_usd)} of ${formatUsd(data.budget.cap_usd)} left this month.`
          }
          confirmDisabled={stale}
          worstCaseUsd={data.worst_case_cost_usd}
          remainingUsd={data.budget.remaining_usd}
          pending={start.isPending}
          statusRef={status}
          onConfirm={() => {
            start.mutate(body());
            close(false);
          }}
          onCancel={() => close(true)}
        />
      ) : null}
    </div>
  );
}

const COUNTS = [10, 20, 40];
const QUIZ_COUNTS = [5, 10, 20];
const KINDS = [
  { value: "qa", label: "Q&A" },
  { value: "cloze", label: "Cloze" },
  { value: "mixed", label: "Both" },
];

export function GeneratePanel({
  lectureId,
  subjectId,
  lectureTitle,
  hasSummary,
}: {
  lectureId: number;
  subjectId: number;
  lectureTitle: string;
  hasSummary: boolean;
}) {
  const ai = useAiStatus();
  const reading = useReading(lectureId);
  const decks = useDecks(subjectId);
  const [deckChoice, setDeckChoice] = useState<string | null>(null);
  const [count, setCount] = useState(20);
  const [kinds, setKinds] = useState("mixed");
  const [quizCount, setQuizCount] = useState(10);
  const [jobs, setJobs] = useState<Record<string, GenerationJob | null | undefined>>({});

  const report = useCallback(
    (kind: GenerationKind, job: GenerationJob | null | undefined) =>
      setJobs((j) => (j[kind] === job ? j : { ...j, [kind]: job })),
    [],
  );

  if (ai.isError && !ai.data) return <ErrorNotice error={ai.error} />;
  if (!ai.data) return null;

  const heading = <h2 className="font-serif text-lg font-semibold">Make study material</h2>;
  if (!ai.data.configured) {
    return (
      <section aria-label="Make study material" className="mb-4 rounded-sm border border-line bg-paper-2 px-4 py-3">
        {heading}
        <p className="mt-1 text-sm">{NOT_CONFIGURED}</p>
      </section>
    );
  }

  const anyActive =
    isJobActive(reading.data) || Object.values(jobs).some((job) => isGenerationActive(job));
  const deckList = decks.data ?? [];
  const deckValue = deckChoice ?? (deckList.length > 0 ? String(deckList[0].id) : "new");
  const deckName = lectureTitle.slice(0, 120);

  return (
    <section aria-label="Make study material" className="mb-4 rounded-sm border border-line bg-paper-2 px-4 py-3">
      {heading}
      {anyActive ? <p className="mt-1 text-sm text-ink-muted">Wait for the current job to finish.</p> : null}
      <div className="mt-3 space-y-4">
        <Block
          heading="Cards"
          kind="cards"
          lectureId={lectureId}
          params={{ count, kinds }}
          body={() => ({
            count,
            kinds,
            ...(deckValue === "new" ? { new_deck_name: deckName } : { deck_id: Number(deckValue) }),
          })}
          question={`Make about ${count} cards`}
          buttonLabel="Generate cards"
          anyActive={anyActive}
          blocked={decks.isPending}
          onEstimate={report}
          options={
            <>
              <label className="flex flex-col gap-1 text-xs font-medium text-ink-muted">
                Deck
                <select
                  className={selectClass}
                  value={deckValue}
                  disabled={decks.isPending}
                  onChange={(e) => setDeckChoice(e.target.value)}
                >
                  {deckList.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                  <option value="new">New deck: {deckName}</option>
                </select>
              </label>
              <label className="flex flex-col gap-1 text-xs font-medium text-ink-muted">
                Cards
                <select className={selectClass} value={count} onChange={(e) => setCount(Number(e.target.value))}>
                  {COUNTS.map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-xs font-medium text-ink-muted">
                Kinds
                <select className={selectClass} value={kinds} onChange={(e) => setKinds(e.target.value)}>
                  {KINDS.map((k) => (
                    <option key={k.value} value={k.value}>
                      {k.label}
                    </option>
                  ))}
                </select>
              </label>
            </>
          }
          done={(job) => {
            const added = job.result?.added ?? 0;
            const deckId = job.result?.deck_id;
            if (added === 0) {
              return (job.result?.dropped?.duplicate ?? 0) > 0
                ? "No new cards: they're already in this deck."
                : "No cards could be made from this lecture.";
            }
            const name = deckList.find((d) => d.id === deckId)?.name ?? "the deck";
            const text = `Added ${plural(added, "card", "cards")} to ${name} (${job.result?.weak ?? 0} weak). `;
            return (
              <>
                {text}
                {deckId ? (
                  <Link to={`/library/decks/${deckId}`} className="text-accent underline">
                    Review them
                  </Link>
                ) : (
                  "Review them in the deck."
                )}
              </>
            );
          }}
        />
        <Block
          heading="Quiz"
          kind="quiz"
          lectureId={lectureId}
          params={{ count: quizCount }}
          body={() => ({ count: quizCount })}
          question={`Make a ${quizCount}-question quiz`}
          buttonLabel="Generate quiz"
          anyActive={anyActive}
          onEstimate={report}
          options={
            <label className="flex flex-col gap-1 text-xs font-medium text-ink-muted">
              Questions
              <select className={selectClass} value={quizCount} onChange={(e) => setQuizCount(Number(e.target.value))}>
                {QUIZ_COUNTS.map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
          }
          done={(job) =>
            job.result?.quiz_id ? (
              <>
                Quiz ready.{" "}
                <Link to={`/quiz/${job.result.quiz_id}`} className="text-accent underline">
                  Take it
                </Link>
              </>
            ) : (
              "No questions could be made from this lecture."
            )
          }
        />
        <Block
          heading="Summary"
          kind="summary"
          lectureId={lectureId}
          params={{}}
          body={() => ({})}
          question="Make a summary"
          buttonLabel={hasSummary ? "Generate again" : "Generate"}
          anyActive={anyActive}
          onEstimate={report}
          done={(job) =>
            (job.result?.added ?? 0) > 0 ? "Summary updated." : "No summary could be made from this lecture."
          }
        />
      </div>
    </section>
  );
}

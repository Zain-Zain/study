import { Check } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";
import { Link } from "react-router";
import { ActivityGrid } from "../components/dashboard/ActivityGrid";
import { LectureStatus } from "../components/lectures/LectureStatus";
import { buttonClass } from "../components/ui/buttonClass";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { Spinner } from "../components/ui/Spinner";
import { plural } from "../lib/plural";
import { useAllLectures, useConversations } from "../services/assistant";
import { useDashboard } from "../services/study";
import { useSubjects } from "../services/subjects";
import type { Dashboard } from "../types/api";
import { PageHeader } from "./PageHeader";

const shortDate = (iso: string) => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
const list = <T,>(v: T[] | undefined) => (Array.isArray(v) ? v : []);

function Section({ title, aside, children, i }: { title: ReactNode; aside?: ReactNode; children: ReactNode; i: number }) {
  return (
    <section className="rise" style={{ "--i": i } as CSSProperties}>
      <div className="mb-3 flex items-baseline justify-between gap-4">
        <h2 className="section-title">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

const rowLink = "underline-offset-3 decoration-line-strong hover:underline";
/** Hairline-divided list, no box around it. */
const rules = "divide-y divide-line border-y border-line";
/** Solid ink button for starting a study session. */
const studyButton =
  "inline-flex min-h-8 items-center justify-center rounded-sm border border-highlight bg-highlight px-3 text-sm font-medium text-on-highlight transition-colors duration-150 hover:opacity-90";

function Stats({ d }: { d: Dashboard }) {
  const secondary: [string, string, boolean][] = [
    ["New", String(d.new_count), false],
    ["Reviewed today", String(d.reviewed_today), false],
    ["Streak", plural(d.streak_days, "day", "days"), d.streak_days > 0],
  ];
  return (
    <dl className="rise flex flex-wrap items-end gap-x-10 gap-y-6 border-y border-line py-6" style={{ "--i": 0 } as CSSProperties}>
      <div className="min-w-36">
        <dt className="text-sm text-ink-muted">Go over</dt>
        <dd
          className={`mt-1 font-display text-[3.5rem] leading-none font-medium tracking-[-0.04em] tabular-nums ${
            d.due_count > 0 ? "text-highlight-ink" : "text-ink"
          }`}
        >
          {d.due_count}
        </dd>
      </div>
      <div className="grid flex-1 grid-cols-3 gap-x-6 sm:border-l sm:border-line sm:pl-10">
        {secondary.map(([label, value, lit]) => (
          <div key={label} className="min-w-0">
            <dt className="truncate text-xs text-ink-muted">{label}</dt>
            <dd className={`mt-1 font-display text-2xl font-medium tracking-tight tabular-nums ${lit ? "text-highlight-ink" : ""}`}>
              {value}
            </dd>
          </div>
        ))}
      </div>
    </dl>
  );
}

function Activity({ activity }: { activity: Dashboard["activity"] }) {
  return (
    <Section
      i={1}
      title={
        <>
          Activity{" "}
          <span className="font-normal text-ink-muted">
            - (inspired by githubs activity meter, star my stuff pls,{" "}
            <a href="https://github.com/Zain-Zain" target="_blank" rel="noreferrer" className="link">
              github
            </a>
            )
          </span>
        </>
      }
    >
      <ActivityGrid activity={activity} />
    </Section>
  );
}

/** Approved cards split into due, new and the rest, with the numbers spelled out next to it. */
function DeckProgress({ deck }: { deck: Dashboard["decks"][number] }) {
  const total = Math.max(deck.approved_count, deck.due_count + deck.new_count);
  const pct = (n: number) => `${total > 0 ? (n / total) * 100 : 0}%`;
  return (
    <div className="flex w-full items-center gap-3 sm:w-auto">
      <div aria-hidden className="flex h-1.5 w-full overflow-hidden rounded-full bg-cell sm:w-28">
        <span className="h-full bg-highlight" style={{ width: pct(deck.due_count) }} />
        <span className="h-full bg-ink-faint" style={{ width: pct(deck.new_count) }} />
      </div>
      <p className="shrink-0 text-xs text-ink-muted tabular-nums">
        <span className={deck.due_count > 0 ? "font-medium text-highlight-ink" : ""}>{deck.due_count} due</span>
        <span className="mx-1.5 text-ink-faint">/</span>
        {deck.new_count} new
        <span className="sr-only">, {plural(total, "card", "cards")} approved</span>
      </p>
    </div>
  );
}

function Decks({ decks }: { decks: Dashboard["decks"] }) {
  return (
    <Section i={2} title="Decks" aside={<Link to="/library" className="text-xs text-ink-muted transition-colors hover:text-ink">Library</Link>}>
      <ul className={rules}>
        {decks.map((deck) => {
          const waiting = deck.due_count + deck.new_count > 0;
          return (
            <li
              key={deck.id}
              className="-mx-3 flex flex-wrap items-center gap-x-6 gap-y-2 rounded-sm px-3 py-3.5 transition-colors duration-150 hover:bg-hover/60"
            >
              <div className="min-w-0 flex-1">
                <Link to={`/library/decks/${deck.id}`} className={`text-[0.95rem] font-medium break-words ${rowLink}`}>
                  {deck.name}
                </Link>
                <p className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-ink-muted">
                  <span>{deck.subject_name}</span>
                  {deck.draft_count > 0 ? (
                    // The deck page opens on its Drafts tab by default.
                    <Link to={`/library/decks/${deck.id}`} className="link text-ink-muted">
                      {deck.draft_count} to review
                    </Link>
                  ) : null}
                </p>
              </div>
              <DeckProgress deck={deck} />
              <Link
                to={`/study?deck=${deck.id}`}
                aria-label={`Study ${deck.name}`}
                className={`inline-flex min-h-7 items-center rounded-sm border px-3 text-xs font-medium transition-colors duration-150 ${
                  waiting
                    ? "border-highlight bg-highlight text-on-highlight hover:opacity-90"
                    : "border-line text-ink-muted hover:border-line-strong hover:text-ink"
                }`}
              >
                Study
              </Link>
            </li>
          );
        })}
      </ul>
    </Section>
  );
}

/** Title on the first line, then quiet metadata: where it lives and when. */
function Meta({ items }: { items: (string | null | undefined)[] }) {
  return (
    <p className="mt-0.5 flex min-w-0 gap-x-3 text-xs text-ink-muted">
      {items.filter(Boolean).map((t, i) => (
        <span key={i} className={i === 0 ? "truncate" : "shrink-0 text-ink-faint tabular-nums"}>
          {t}
        </span>
      ))}
    </p>
  );
}

function Empty({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="border-y border-line py-4">
      <p className="text-sm font-medium">{title}</p>
      <p className="mt-1 text-sm text-ink-muted">{children}</p>
    </div>
  );
}

function RecentLectures() {
  const lectures = useAllLectures()
    .flatMap(({ subject, lectures }) => list(lectures).map((l) => ({ ...l, subjectName: subject.name })))
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
    .slice(0, 5);
  return (
    <Section i={1} title="Recent lectures">
      {lectures.length === 0 ? (
        <Empty title="No lectures yet">
          Upload a PDF in the{" "}
          <Link to="/library" className="link">
            Library
          </Link>{" "}
          and it shows up here.
        </Empty>
      ) : (
        <ul className={rules}>
          {lectures.map((l) => (
            <li key={l.id} className="py-2.5 text-sm">
              <Link to={`/library/lectures/${l.id}`} className={`block truncate font-medium ${rowLink}`} title={l.title}>
                {l.title}
              </Link>
              <div className="flex items-center justify-between gap-3">
                <Meta items={[l.subjectName, shortDate(l.created_at)]} />
                {l.status === "ready" ? null : <LectureStatus lecture={l} />}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

function RecentQuizzes({ quizzes }: { quizzes: Dashboard["recent_quizzes"] }) {
  return (
    <Section i={2} title="Recent quizzes">
      {quizzes.length === 0 ? (
        <Empty title="No quizzes yet">
          Open a lecture in the{" "}
          <Link to="/library" className="link">
            Library
          </Link>{" "}
          and choose Quiz under Make study material. Your scores land here.
        </Empty>
      ) : (
        <ul className={rules}>
          {quizzes.map((q) => (
            <li key={q.id} className="flex items-baseline justify-between gap-3 py-2.5 text-sm">
              <div className="min-w-0">
                <Link to={`/quiz/${q.id}`} className={`block truncate font-medium ${rowLink}`}>
                  {q.title}
                </Link>
                {q.lecture_title ? <Meta items={[q.lecture_title]} /> : null}
              </div>
              <span className="shrink-0 text-xs text-ink-muted tabular-nums">
                {q.last_score ? `${q.last_score.correct} / ${q.last_score.total}` : "Not taken yet"}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

function RecentChats() {
  const chats = list(useConversations().data).slice(0, 3);
  if (chats.length === 0) return null;
  return (
    <Section i={3} title="Recent questions">
      <ul className={rules}>
        {chats.map((c) => (
          <li key={c.id} className="py-2.5 text-sm">
            <Link to={`/assistant/${c.id}`} className={`block truncate ${rowLink}`} title={c.title}>
              {c.title}
            </Link>
          </li>
        ))}
      </ul>
    </Section>
  );
}

/** The real path from nothing to studying, ticked off from what actually exists. */
function GettingStarted({ d }: { d: Dashboard }) {
  const subjects = list(useSubjects().data);
  const lectures = useAllLectures().flatMap((s) => list(s.lectures));
  const steps: { label: string; detail: string; done: boolean; to: string; action: string }[] = [
    { label: "Create a subject", detail: "Subjects group lectures and decks for one course.", done: subjects.length > 0, to: "/library", action: "Go to Library" },
    { label: "Upload a lecture PDF", detail: "Every slide's text is pulled out so it can be searched and used.", done: lectures.length > 0, to: subjects[0] ? `/library/subjects/${subjects[0].id}` : "/library", action: "Upload" },
    { label: "Make flashcards", detail: "Open a lecture and generate cards, then approve the ones you want.", done: d.decks.length > 0, to: lectures[0] ? `/library/lectures/${lectures[0].id}` : "/library", action: "Open lecture" },
    { label: "Study what's due", detail: "Cards come back on a spaced schedule as you rate them.", done: d.activity.some((a) => a.reviews > 0), to: "/study", action: "Study" },
  ];
  const next = steps.findIndex((s) => !s.done);
  return (
    <Section i={0} title="Getting started" aside={<span className="text-xs text-ink-muted tabular-nums">{steps.filter((s) => s.done).length} of {steps.length} done</span>}>
      <ol className={rules}>
        {steps.map((s, i) => (
          <li key={s.label} className="flex items-start gap-3 py-3.5">
            <span
              aria-hidden
              className={`mt-px flex size-5 shrink-0 items-center justify-center rounded-full border text-[0.7rem] tabular-nums ${
                s.done ? "border-ink bg-ink text-paper" : i === next ? "border-ink text-ink" : "border-line-strong text-ink-faint"
              }`}
            >
              {s.done ? <Check className="size-3" strokeWidth={3} /> : i + 1}
            </span>
            <div className="min-w-0 flex-1">
              <p className={`text-sm font-medium ${s.done ? "text-ink-muted line-through decoration-ink-faint" : ""}`}>
                {s.label}
                <span className="sr-only">{s.done ? " (done)" : ""}</span>
              </p>
              <p className="mt-0.5 text-sm text-ink-muted">{s.detail}</p>
            </div>
            {i === next ? (
              <Link to={s.to} className={`${buttonClass("primary")} !min-h-7 !px-2.5 !text-xs`}>
                {s.action}
              </Link>
            ) : null}
          </li>
        ))}
      </ol>
    </Section>
  );
}

export default function DashboardPage() {
  const dash = useDashboard();
  const d = dash.data;
  const total = d ? d.due_count + d.new_count : 0;

  return (
    <>
      <PageHeader title="Dashboard - very WIP">
        {d && d.decks.length > 0 ? (
          <div className="flex gap-2">
            <Link to="/library" className={buttonClass()}>
              Upload a lecture
            </Link>
            {total > 0 ? (
              <Link to="/study" className={studyButton}>
                Start studying
              </Link>
            ) : null}
          </div>
        ) : null}
      </PageHeader>

      {dash.isPending ? <Spinner label="Loading dashboard" /> : null}
      {dash.isError ? <ErrorNotice error={dash.error} /> : null}

      {d ? (
        <div className="grid gap-x-10 gap-y-10 lg:grid-cols-[minmax(0,1fr)_18rem]">
          <div className="flex min-w-0 flex-col gap-10">
            {d.decks.length === 0 ? (
              <GettingStarted d={d} />
            ) : (
              <>
                <Stats d={d} />
                <Activity activity={d.activity} />
                <Decks decks={d.decks} />
              </>
            )}
          </div>
          <div className="flex min-w-0 flex-col gap-10">
            <RecentLectures />
            {d.decks.length > 0 ? <RecentQuizzes quizzes={d.recent_quizzes} /> : null}
            <RecentChats />
          </div>
        </div>
      ) : null}
    </>
  );
}

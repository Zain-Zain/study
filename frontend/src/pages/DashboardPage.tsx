import { Check } from "lucide-react";
import type { ReactNode } from "react";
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

function Section({ title, aside, children }: { title: ReactNode; aside?: ReactNode; children: ReactNode }) {
  return (
    <section>
      <div className="mb-3 flex items-baseline justify-between gap-4">
        <h2 className="section-title">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

const quiet = "rounded-lg border border-line bg-paper-2 px-4 py-3 text-sm text-ink-muted";
const rowLink = "underline-offset-3 decoration-line-strong hover:underline";

function Stats({ d }: { d: Dashboard }) {
  const stats: [string, string][] = [
    ["Due today", String(d.due_count)],
    ["New", String(d.new_count)],
    ["Reviewed today", String(d.reviewed_today)],
    ["Streak", plural(d.streak_days, "day", "days")],
  ];
  return (
    <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-4">
      {stats.map(([label, value]) => (
        <div key={label} className="bg-surface px-4 py-3">
          <dt className="text-xs text-ink-muted">{label}</dt>
          <dd className="mt-1 text-lg font-semibold tracking-tight tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Activity({ activity }: { activity: Dashboard["activity"] }) {
  return (
    <Section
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
      <div className="panel px-4 pt-4 pb-3">
        <ActivityGrid activity={activity} />
      </div>
    </Section>
  );
}

function Decks({ decks }: { decks: Dashboard["decks"] }) {
  return (
    <Section title="Decks" aside={<Link to="/library" className="text-xs text-ink-muted transition-colors hover:text-ink">Library</Link>}>
      <ul className="divide-y divide-line panel">
        {decks.map((deck) => (
          <li key={deck.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3 text-sm">
            <div className="min-w-0 flex-1">
              <Link to={`/library/decks/${deck.id}`} className={`font-medium break-words ${rowLink}`}>
                {deck.name}
              </Link>
              <p className="mt-0.5 text-xs text-ink-muted">
                {deck.subject_name}
                {deck.draft_count > 0 ? (
                  <>
                    {", "}
                    {/* The deck page opens on its Drafts tab by default. */}
                    <Link to={`/library/decks/${deck.id}`} className="link">
                      {deck.draft_count} to review
                    </Link>
                  </>
                ) : null}
              </p>
            </div>
            <p className="text-xs text-ink-muted tabular-nums">
              <span className={deck.due_count > 0 ? "font-medium text-ink" : ""}>{deck.due_count} due</span>
              {", "}
              {deck.new_count} new
            </p>
            <Link to={`/study?deck=${deck.id}`} aria-label={`Study ${deck.name}`} className={`${buttonClass()} !min-h-7 !px-2.5 !text-xs`}>
              Study
            </Link>
          </li>
        ))}
      </ul>
    </Section>
  );
}

function RecentLectures() {
  const lectures = useAllLectures()
    .flatMap(({ subject, lectures }) => list(lectures).map((l) => ({ ...l, subjectName: subject.name })))
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
    .slice(0, 5);
  return (
    <Section title="Recent lectures">
      {lectures.length === 0 ? (
        <p className={quiet}>Lectures you upload show up here.</p>
      ) : (
        <ul className="divide-y divide-line panel">
          {lectures.map((l) => (
            <li key={l.id} className="px-4 py-2.5 text-sm">
              <Link to={`/library/lectures/${l.id}`} className={`block truncate font-medium ${rowLink}`} title={l.title}>
                {l.title}
              </Link>
              <div className="mt-1 flex items-center justify-between gap-3 text-xs text-ink-muted">
                <span className="truncate">
                  {l.subjectName}, {shortDate(l.created_at)}
                </span>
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
    <Section title="Recent quizzes">
      {quizzes.length === 0 ? (
        <p className={quiet}>No quizzes yet.</p>
      ) : (
        <ul className="divide-y divide-line panel">
          {quizzes.map((q) => (
            <li key={q.id} className="flex items-baseline justify-between gap-3 px-4 py-2.5 text-sm">
              <div className="min-w-0">
                <Link to={`/quiz/${q.id}`} className={`block truncate font-medium ${rowLink}`}>
                  {q.title}
                </Link>
                {q.lecture_title ? <p className="mt-0.5 truncate text-xs text-ink-muted">{q.lecture_title}</p> : null}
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
    <Section title="Recent questions">
      <ul className="divide-y divide-line panel">
        {chats.map((c) => (
          <li key={c.id} className="px-4 py-2.5 text-sm">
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
    <Section title="Getting started" aside={<span className="text-xs text-ink-muted tabular-nums">{steps.filter((s) => s.done).length} of {steps.length} done</span>}>
      <ol className="divide-y divide-line panel">
        {steps.map((s, i) => (
          <li key={s.label} className="flex items-start gap-3 px-4 py-3.5">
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
              <Link to="/study" className={buttonClass("primary")}>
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

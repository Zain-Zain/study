import { Link } from "react-router";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { Spinner } from "../components/ui/Spinner";
import { plural } from "../lib/plural";
import { useDashboard } from "../services/study";
import type { Dashboard } from "../types/api";
import { PageHeader } from "./PageHeader";

const th = "px-4 py-2 text-left font-medium text-ink-muted";
const thNum = "px-4 py-2 text-right font-medium text-ink-muted";
const tdNum = "px-4 py-2 text-right font-mono text-xs";
const h2 = "mb-2 text-sm font-semibold uppercase tracking-wide text-ink-muted";

// Dates are plain calendar days, so parse them as UTC and format as UTC to avoid a day shift.
const dayLabel = (date: string, options: Intl.DateTimeFormatOptions) =>
  new Date(`${date}T00:00:00Z`).toLocaleDateString(undefined, { ...options, timeZone: "UTC" });

function Activity({ activity }: { activity: Dashboard["activity"] }) {
  const max = Math.max(0, ...activity.map((a) => a.reviews));
  return (
    <section className="mb-6">
      <h2 className={h2}>Last 14 days</h2>
      <div aria-hidden className="flex h-16 items-end gap-1">
        {activity.map((a) => (
          <div
            key={a.date}
            title={`${dayLabel(a.date, { weekday: "short", day: "numeric", month: "short" })}: ${plural(a.reviews, "review", "reviews")}`}
            className={`flex-1 rounded-xs ${a.reviews > 0 ? "bg-accent" : "bg-line"}`}
            style={{ height: max > 0 ? `${Math.max(4, (a.reviews / max) * 100)}%` : "4%" }}
          />
        ))}
      </div>
      {max === 0 ? <p className="mt-2 text-sm text-ink-muted">No reviews in the last 14 days.</p> : null}
      <table className="sr-only">
        <caption>Reviews per day, last 14 days</caption>
        <thead>
          <tr>
            <th scope="col">Date</th>
            <th scope="col">Reviews</th>
          </tr>
        </thead>
        <tbody>
          {activity.map((a) => (
            <tr key={a.date}>
              <th scope="row">{dayLabel(a.date, { weekday: "long", day: "numeric", month: "short" })}</th>
              <td>{a.reviews}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export default function DashboardPage() {
  const dash = useDashboard();
  const d = dash.data;
  const total = d ? d.due_count + d.new_count : 0;
  const stats: [string, string][] = d
    ? [
        ["Due today", String(d.due_count)],
        ["New", String(d.new_count)],
        ["Reviewed today", String(d.reviewed_today)],
        ["Streak", plural(d.streak_days, "day", "days")],
        ["Retention (30 days)", d.retention_30d === null ? "—" : `${Math.round(d.retention_30d * 100)}%`],
      ]
    : [];

  return (
    <>
      <PageHeader title="Dashboard - very WIP" />
      {dash.isPending ? <Spinner label="Loading dashboard" /> : null}
      {dash.isError ? <ErrorNotice error={dash.error} /> : null}
      {d && d.decks.length === 0 ? (
        <EmptyState
          title="Nothing here yet. Upload a lecture in the Library to get started."
          action={
            <Link to="/library" className="text-sm text-accent underline">
              Go to Library
            </Link>
          }
        />
      ) : null}
      {d && d.decks.length > 0 ? (
        <>
          <dl className="mb-4 grid grid-cols-2 divide-line rounded-sm border border-line text-sm sm:grid-cols-5 sm:divide-x">
            {stats.map(([label, value]) => (
              <div key={label} className="px-4 py-2.5">
                <dt className="text-ink-muted">{label}</dt>
                <dd className="font-mono text-base">{value}</dd>
              </div>
            ))}
          </dl>
          <div className="mb-6">
            {total > 0 ? (
              <Link
                to="/study"
                className="inline-flex min-h-8 items-center rounded-sm border border-accent bg-accent px-3 text-sm font-medium text-paper hover:bg-accent-hover"
              >
                Study now ({total})
              </Link>
            ) : (
              <p className="text-sm text-ink-muted">Nothing due</p>
            )}
          </div>

          <Activity activity={d.activity} />

          <section className="mb-6">
            <h2 className={h2}>Decks</h2>
            <div className="relative overflow-x-auto rounded-sm border border-line">
              <table className="w-full text-sm">
                <thead className="border-b border-line">
                  <tr>
                    <th scope="col" className={th}>Deck</th>
                    <th scope="col" className={th}>Subject</th>
                    <th scope="col" className={thNum}>Due</th>
                    <th scope="col" className={thNum}>New</th>
                    <th scope="col" className={th}>Drafts</th>
                    <th scope="col" className={th}>
                      <span className="sr-only">Study</span>
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {d.decks.map((deck) => (
                    <tr key={deck.id}>
                      <td className="px-4 py-2">
                        <Link to={`/library/decks/${deck.id}`} className="text-accent underline">
                          {deck.name}
                        </Link>
                      </td>
                      <td className="px-4 py-2 text-ink-muted">{deck.subject_name}</td>
                      <td className={tdNum}>{deck.due_count}</td>
                      <td className={tdNum}>{deck.new_count}</td>
                      <td className="px-4 py-2">
                        {deck.draft_count > 0 ? (
                          // The deck page opens on its Drafts tab by default.
                          <Link to={`/library/decks/${deck.id}`} className="text-accent underline">
                            {deck.draft_count} to review
                          </Link>
                        ) : (
                          <span className="text-ink-muted">—</span>
                        )}
                      </td>
                      <td className="px-4 py-2 text-right">
                        <Link
                          to={`/study?deck=${deck.id}`}
                          aria-label={`Study ${deck.name}`}
                          className="text-accent underline"
                        >
                          Study
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section>
            <h2 className={h2}>Recent quizzes</h2>
            {d.recent_quizzes.length === 0 ? (
              <p className="text-sm text-ink-muted">No quizzes yet.</p>
            ) : (
              <ul className="divide-y divide-line rounded-sm border border-line text-sm">
                {d.recent_quizzes.map((q) => (
                  <li key={q.id} className="flex flex-wrap justify-between gap-x-4 gap-y-1 px-4 py-2.5">
                    <span>
                      <Link to={`/quiz/${q.id}`} className="text-accent underline">
                        {q.title}
                      </Link>
                      {q.lecture_title ? <span className="text-ink-muted"> · {q.lecture_title}</span> : null}
                    </span>
                    <span className="font-mono text-xs text-ink-muted">
                      {q.last_score ? `${q.last_score.correct} / ${q.last_score.total}` : "Not taken yet"}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      ) : null}
    </>
  );
}

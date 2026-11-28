import { useEffect, useRef } from "react";
import { actions, level } from "../../lib/activity";
import { plural } from "../../lib/plural";
import type { Dashboard } from "../../types/api";

type Day = Dashboard["activity"][number];

// Dates are plain calendar days, so parse and format them as UTC to avoid a day shift.
const parse = (date: string) => new Date(`${date}T00:00:00Z`);
const fmt = (date: string, options: Intl.DateTimeFormatOptions) =>
  parse(date).toLocaleDateString(undefined, { ...options, timeZone: "UTC" });

// empty days are a quiet step off the paper; busier days fill in towards full ink
const LEVELS = ["bg-cell", "bg-highlight/30", "bg-highlight/55", "bg-highlight/80", "bg-highlight"];
const WEEKDAYS = ["Mon", "", "Wed", "", "Fri", "", ""];

function describe(d: Day) {
  const parts = [
    d.reviews ? plural(d.reviews, "card reviewed", "cards reviewed") : null,
    d.quiz_answers ? plural(d.quiz_answers, "quiz answer", "quiz answers") : null,
  ].filter(Boolean);
  const when = fmt(d.date, { weekday: "short", day: "numeric", month: "short", year: "numeric" });
  return `${parts.length ? parts.join(", ") : "No activity"} on ${when}`;
}

export function ActivityGrid({ activity }: { activity: Dashboard["activity"] }) {
  const scroller = useRef<HTMLDivElement>(null);
  // narrow screens scroll the grid sideways, so start at today
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollLeft = el.scrollWidth;
  }, []);

  if (activity.length === 0) return null;
  const max = Math.max(0, ...activity.map(actions));
  // weeks are columns starting on Monday, so pad the first column
  const pad = (parse(activity[0].date).getUTCDay() + 6) % 7;
  const cells: (Day | null)[] = [...Array<null>(pad).fill(null), ...activity];
  const weeks = Math.ceil(cells.length / 7);

  // a month label sits over the first week that contains that month's 1st
  const months: { col: number; label: string }[] = [];
  cells.forEach((d, i) => {
    if (!d || parse(d.date).getUTCDate() !== 1) return;
    const col = Math.floor(i / 7);
    if (months.length && col - months[months.length - 1].col < 3) return;
    months.push({ col, label: fmt(d.date, { month: "short" }) });
  });
  if (!months.length || months[0].col > 2) months.unshift({ col: 0, label: fmt(activity[0].date, { month: "short" }) });

  const cols = { gridTemplateColumns: `repeat(${weeks}, minmax(0, 1fr))` };
  return (
    <div>
      <div ref={scroller} className="overflow-x-auto pb-1">
        <div className="grid min-w-[38rem] grid-cols-[1.75rem_1fr] gap-x-2">
          <div />
          {/* same columns as the cells below, so each label starts exactly over its week */}
          <div aria-hidden className="mb-1.5 grid gap-x-[3px] text-xs text-ink-faint" style={cols}>
            {months.map((m) => (
              <span key={m.col} className="row-start-1 whitespace-nowrap" style={{ gridColumnStart: m.col + 1 }}>
                {m.label}
              </span>
            ))}
          </div>
          <div aria-hidden className="grid grid-rows-7 gap-[3px] text-[0.7rem] leading-none text-ink-faint">
            {WEEKDAYS.map((w, i) => (
              <span key={i} className="flex items-center">
                {w}
              </span>
            ))}
          </div>
          <div
            role="img"
            aria-label={`Study activity over the last 12 months: ${plural(
              activity.filter((d) => actions(d) > 0).length,
              "day",
              "days",
            )} with activity`}
            className="grid grid-flow-col grid-rows-7 gap-[3px]"
            style={cols}
          >
            {cells.map((d, i) =>
              d ? (
                <div
                  key={d.date}
                  title={describe(d)}
                  data-level={level(actions(d), max)}
                  className={`aspect-square rounded-[2px] ${LEVELS[level(actions(d), max)]}`}
                />
              ) : (
                <div key={`pad-${i}`} />
              ),
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

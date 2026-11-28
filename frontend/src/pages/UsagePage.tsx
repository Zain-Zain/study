import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { Spinner } from "../components/ui/Spinner";
import { Button } from "../components/ui/Button";
import { formatGbp, USD_TO_GBP } from "../lib/money";
import { useUsage } from "../services/ai";
import type { Usage } from "../types/api";
import { PageHeader } from "./PageHeader";

const OPERATION_LABELS: Record<string, string> = {
  slide_vision: "Slide reading",
  generate_cards: "Card generation",
  generate_quiz: "Quiz generation",
  generate_summary: "Summary",
};

const currentMonth = () => new Date().toISOString().slice(0, 7);

function shiftMonth(month: string, by: number) {
  const [y, m] = month.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1 + by, 1)).toISOString().slice(0, 7);
}

function monthLabel(month: string) {
  return new Date(`${month}-01T00:00:00Z`).toLocaleDateString("en-US", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}

const count = (n: number) => n.toLocaleString("en-US");

const th = "px-4 py-2 text-left font-medium text-ink-muted";
const thNum = "px-4 py-2 text-right font-medium text-ink-muted";
const tdNum = "px-4 py-2 text-right font-mono text-xs";

function Budget({ usage, month }: { usage: Usage; month: string }) {
  const { app_cap_usd, app_spent_usd, user_cap_usd, user_spent_usd } = usage.budget;
  const cap = Number(app_cap_usd);
  const spent = Number(app_spent_usd);
  const pct = cap > 0 ? Math.min(100, (spent / cap) * 100) : 0;
  const text = `${formatGbp(app_spent_usd)} of ${formatGbp(app_cap_usd)}`;
  return (
    <div className="mb-6">
      <p className="text-sm">Spent {text} {month === currentMonth() ? "this month" : `in ${monthLabel(month)}`}</p>
      <div
        role="meter"
        aria-label="Monthly AI budget"
        aria-valuemin={0}
        aria-valuemax={cap}
        aria-valuenow={Math.min(spent, cap)}
        aria-valuetext={`${text} used`}
        className="mt-2 h-1.5 max-w-md overflow-hidden rounded-sm bg-line"
      >
        <div className="h-full bg-accent" style={{ width: `${pct}%` }} />
      </div>
      {user_cap_usd !== null ? (
        <p className="mt-2 text-sm text-ink-muted">
          Your limit: {formatGbp(user_spent_usd)} of {formatGbp(user_cap_usd)}
        </p>
      ) : null}
    </div>
  );
}

function Totals({ usage }: { usage: Usage }) {
  const t = usage.totals;
  const rows: [string, string][] = [
    ["Calls", count(t.calls)],
    ["Input tokens", count(t.input_tokens)],
    ["Output tokens", count(t.output_tokens)],
    ["Cache writes", count(t.cache_creation_input_tokens)],
    ["Cache reads", count(t.cache_read_input_tokens)],
    ["Cost", formatGbp(t.cost_usd)],
  ];
  return (
    <dl className="mb-6 divide-y divide-line rounded-sm border border-line text-sm">
      {rows.map(([label, value]) => (
        <div key={label} className="flex justify-between gap-4 px-4 py-2.5">
          <dt className="text-ink-muted">{label}</dt>
          <dd className="font-mono text-xs leading-5">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Tables({ usage }: { usage: Usage }) {
  return (
    <>
      <div className="relative mb-6 overflow-x-auto rounded-sm border border-line">
        <table className="w-full text-sm">
          <caption className="px-4 py-2 text-left text-sm font-semibold">By operation</caption>
          <thead className="border-y border-line bg-paper-2">
            <tr>
              <th scope="col" className={th}>Operation</th>
              <th scope="col" className={thNum}>Calls</th>
              <th scope="col" className={thNum}>Input tokens</th>
              <th scope="col" className={thNum}>Output tokens</th>
              <th scope="col" className={thNum}>Cost</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {usage.by_operation.map((row) => (
              <tr key={row.operation}>
                <th scope="row" className="px-4 py-2 text-left font-normal">
                  {OPERATION_LABELS[row.operation] ?? row.operation}
                </th>
                <td className={tdNum}>{count(row.calls)}</td>
                <td className={tdNum}>{count(row.input_tokens)}</td>
                <td className={tdNum}>{count(row.output_tokens)}</td>
                <td className={tdNum}>{formatGbp(row.cost_usd)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="relative overflow-x-auto rounded-sm border border-line">
        <table className="w-full text-sm">
          <caption className="px-4 py-2 text-left text-sm font-semibold">By day</caption>
          <thead className="border-y border-line bg-paper-2">
            <tr>
              <th scope="col" className={th}>Date</th>
              <th scope="col" className={thNum}>Calls</th>
              <th scope="col" className={thNum}>Cost</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {usage.by_day.map((row) => (
              <tr key={row.date}>
                <th scope="row" className="px-4 py-2 text-left font-mono text-xs font-normal">
                  {row.date}
                </th>
                <td className={tdNum}>{count(row.calls)}</td>
                <td className={tdNum}>{formatGbp(row.cost_usd)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export default function UsagePage() {
  const [month, setMonth] = useState(currentMonth);
  const usage = useUsage(month);
  const atCurrent = month >= currentMonth();
  return (
    <>
      <PageHeader title="Usage">
        <div className="flex items-center gap-1">
          <Button variant="ghost" aria-label="Previous month" className="!px-2" onClick={() => setMonth(shiftMonth(month, -1))}>
            <ChevronLeft aria-hidden className="size-4" />
          </Button>
          <span className="min-w-32 text-center text-sm font-medium">{monthLabel(month)}</span>
          <Button
            variant="ghost"
            aria-label="Next month"
            className="!px-2"
            disabled={atCurrent}
            onClick={() => setMonth(shiftMonth(month, 1))}
          >
            <ChevronRight aria-hidden className="size-4" />
          </Button>
        </div>
      </PageHeader>
      <p className="-mt-2 mb-4 text-xs text-ink-muted">Amounts in pounds, converted at £{USD_TO_GBP} per $1.</p>
      {usage.isPending ? <Spinner label="Loading usage" /> : null}
      {usage.isError ? <ErrorNotice error={usage.error} /> : null}
      {usage.data ? (
        <>
          <Budget usage={usage.data} month={month} />
          {usage.data.totals.calls === 0 ? (
            <EmptyState title={`No AI calls in ${monthLabel(month)}.`} />
          ) : (
            <>
              <Totals usage={usage.data} />
              <Tables usage={usage.data} />
            </>
          )}
        </>
      ) : null}
    </>
  );
}

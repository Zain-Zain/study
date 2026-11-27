import { useState } from "react";
import { Button } from "../components/ui/Button";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { Spinner } from "../components/ui/Spinner";
import { Link } from "react-router";
import { formatUsd } from "../lib/money";
import { ApiError } from "../services/api";
import { useAiStatus } from "../services/ai";
import { useHealth } from "../services/health";
import { useStudySettings, useUpdateStudySettings } from "../services/study";
import { PageHeader } from "./PageHeader";

function StudySection() {
  const settings = useStudySettings();
  const update = useUpdateStudySettings();
  const [draft, setDraft] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const value = draft ?? (settings.data ? String(settings.data.new_cards_per_day) : "");
  const fieldError = update.error instanceof ApiError ? update.error.fields?.new_cards_per_day : undefined;
  const error = fieldError ? "Use a whole number from 0 to 200." : null;

  return (
    <>
      <h2 className="mb-2 mt-8 text-sm font-semibold uppercase tracking-wide text-ink-muted">Study</h2>
      {settings.isError ? <ErrorNotice error={settings.error} /> : null}
      <form
        noValidate
        className="flex flex-wrap items-start gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          setSaved(false);
          update.mutate({ new_cards_per_day: Number(value) }, { onSuccess: () => { setDraft(null); setSaved(true); } });
        }}
      >
        <div>
          <label htmlFor="new-cards" className="block text-sm">New cards per day</label>
          <input
            id="new-cards"
            type="number"
            min={0}
            max={200}
            step={1}
            value={value}
            disabled={!settings.data}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? "new-cards-error" : undefined}
            onChange={(e) => { setDraft(e.target.value); setSaved(false); update.reset(); }}
            className="mt-1 w-28 rounded-sm border border-line bg-paper px-2 py-1 font-mono text-sm"
          />
        </div>
        <Button type="submit" variant="primary" disabled={!settings.data || value === "" || update.isPending} className="mt-6">
          Save
        </Button>
      </form>
      {error ? (
        <p id="new-cards-error" role="alert" className="mt-1 text-sm text-danger">
          {error}
        </p>
      ) : null}
      {update.error && !fieldError ? (
        <div className="mt-2">
          <ErrorNotice error={update.error} />
        </div>
      ) : null}
      <p role="status" className="mt-1 text-sm text-ink-muted">{saved ? "Saved." : ""}</p>
    </>
  );
}

export default function SettingsPage() {
  const health = useHealth();
  const status = useAiStatus();
  return (
    <>
      <PageHeader title="Settings" />
      <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-ink-muted">AI status</h2>
      {health.isPending ? <Spinner /> : null}
      {health.isError ? <ErrorNotice error={health.error} /> : null}
      {health.data ? (
        <dl className="divide-y divide-line rounded-sm border border-line text-sm">
          <div className="flex justify-between gap-4 px-4 py-2.5">
            <dt className="text-ink-muted">Anthropic API key</dt>
            <dd className="text-right">
              {health.data.ai.configured ? (
                "Configured"
              ) : (
                <>
                  Not configured. Add <code className="font-mono text-xs">ANTHROPIC_API_KEY</code> to{" "}
                  <code className="font-mono text-xs">backend/.env</code> and restart the backend.
                </>
              )}
            </dd>
          </div>
          <div className="flex justify-between gap-4 px-4 py-2.5">
            <dt className="text-ink-muted">Model</dt>
            <dd className="font-mono text-xs leading-5">{health.data.ai.model}</dd>
          </div>
          <div className="flex justify-between gap-4 px-4 py-2.5">
            <dt className="text-ink-muted">Monthly budget</dt>
            <dd className="text-right">
              {status.data ? (
                <>
                  <span>
                    {formatUsd(status.data.spent_usd)} of {formatUsd(status.data.monthly_cap_usd)} used
                  </span>{" "}
                  <Link to="/usage" className="text-accent underline">
                    View usage
                  </Link>
                </>
              ) : status.isError ? (
                "Couldn't load the budget."
              ) : (
                "Loading…"
              )}
            </dd>
          </div>
        </dl>
      ) : null}
      <StudySection />
    </>
  );
}

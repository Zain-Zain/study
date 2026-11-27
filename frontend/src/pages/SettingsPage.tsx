import { ErrorNotice } from "../components/ui/ErrorNotice";
import { Spinner } from "../components/ui/Spinner";
import { Link } from "react-router";
import { formatUsd } from "../lib/money";
import { useAiStatus } from "../services/ai";
import { useHealth } from "../services/health";
import { PageHeader } from "./PageHeader";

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
    </>
  );
}

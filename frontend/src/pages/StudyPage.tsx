import { useState } from "react";
import { useSearchParams } from "react-router";
import { StudySession } from "../components/study/StudySession";
import { Button } from "../components/ui/Button";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { Spinner } from "../components/ui/Spinner";
import { useDashboard } from "../services/study";
import { PageHeader } from "./PageHeader";

export default function StudyPage() {
  const [params] = useSearchParams();
  const dashboard = useDashboard();
  const [deck, setDeck] = useState(params.get("deck") ?? "all");
  // The id is frozen at "Start studying", so changing the select mid-session does nothing.
  const [started, setStarted] = useState<{ deckId?: number } | null>(null);

  // A running session must survive a failed background refetch of the dashboard.
  if (started) {
    return (
      <>
        <PageHeader title="Study" />
        <StudySession deckId={started.deckId} />
      </>
    );
  }
  if (dashboard.isError) return <ErrorNotice error={dashboard.error} />;
  if (dashboard.isPending) return <Spinner label="Loading decks" />;

  const data = dashboard.data;
  const picked = data.decks.find((d) => String(d.id) === deck);
  const counts = picked ?? data;
  const label = (name: string, c: { due_count: number; new_count: number }) =>
    `${name} (${c.due_count} due, ${c.new_count} new)`;

  return (
    <>
      <PageHeader title="Study" />
      <div className="flex max-w-prose flex-wrap items-end gap-3">
        <label className="text-sm">
          <span className="mb-1 block font-medium">Deck</span>
          <select
            value={picked ? deck : "all"}
            onChange={(e) => setDeck(e.target.value)}
            className="min-h-8 rounded-sm border border-line bg-paper px-2 text-sm"
          >
            <option value="all">{label("All decks", data)}</option>
            {data.decks.map((d) => (
              <option key={d.id} value={d.id}>
                {label(`${d.name} · ${d.subject_name}`, d)}
              </option>
            ))}
          </select>
        </label>
        <Button variant="primary" onClick={() => setStarted({ deckId: picked?.id })}>
          Start studying
        </Button>
      </div>
      <p className="mt-3 text-sm text-ink-muted">
        {counts.due_count} due, {counts.new_count} new.
      </p>
    </>
  );
}

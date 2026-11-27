import { useSummary } from "../../services/generation";
import { SlideChips } from "../cards/SlideChips";
import { ErrorNotice } from "../ui/ErrorNotice";
import { Spinner } from "../ui/Spinner";

export function SummaryView({ lectureId }: { lectureId: number }) {
  const summary = useSummary(lectureId);
  return (
    <section aria-label="Summary" className="mb-6">
      <h2 className="font-serif text-lg font-semibold">Summary</h2>
      {summary.isPending ? <Spinner label="Loading summary" /> : null}
      {summary.isError ? <ErrorNotice error={summary.error} /> : null}
      {summary.data === null ? <p className="mt-1 text-sm text-ink-muted">No summary yet.</p> : null}
      {summary.data?.sections.map((section, i) => (
        <div key={i} className="mt-4">
          <h3 className="font-serif text-base font-semibold">{section.heading}</h3>
          <ul className="mt-1 list-disc space-y-1 pl-5 font-serif text-base">
            {section.points.map((point, j) => (
              <li key={j}>{point}</li>
            ))}
          </ul>
          <div className="mt-2">
            <SlideChips lectureId={lectureId} slides={section.slides} />
          </div>
        </div>
      ))}
    </section>
  );
}

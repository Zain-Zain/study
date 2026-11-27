import { Pencil, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { Breadcrumb } from "../components/layout/Breadcrumb";
import { GeneratePanel } from "../components/lectures/GeneratePanel";
import { SummaryView } from "../components/lectures/SummaryView";
import { ReadingPanel } from "../components/lectures/ReadingPanel";
import { ReprocessButton } from "../components/lectures/ReprocessButton";
import { LectureStatus } from "../components/lectures/LectureStatus";
import { SlideList } from "../components/lectures/SlideList";
import { Button } from "../components/ui/Button";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { fieldMessage } from "../components/ui/fieldMessage";
import { NameForm } from "../components/ui/NameForm";
import { Spinner } from "../components/ui/Spinner";
import { ApiError } from "../services/api";
import { isJobActive, useReading } from "../services/ai";
import {
  useDeleteLecture,
  useLecture,
  useRenameLecture,
  useSlides,
  useSubject,
} from "../services/lectures";
import { useSummary } from "../services/generation";
import { plural } from "../lib/plural";
import type { LectureDetail } from "../types/api";

function LectureTitle({ lecture }: { lecture: LectureDetail }) {
  const navigate = useNavigate();
  const [mode, setMode] = useState<"view" | "rename" | "delete">("view");
  const rename = useRenameLecture();
  const remove = useDeleteLecture();

  const renameBtn = useRef<HTMLButtonElement>(null);
  const deleteBtn = useRef<HTMLButtonElement>(null);
  const returnFocusTo = useRef<"rename" | "delete" | null>(null);

  useEffect(() => {
    if (mode !== "view" || !returnFocusTo.current) return;
    (returnFocusTo.current === "delete" ? deleteBtn : renameBtn).current?.focus();
    returnFocusTo.current = null;
  }, [mode]);

  function back() {
    if (mode !== "view") returnFocusTo.current = mode;
    setMode("view");
    rename.reset();
    remove.reset();
  }

  if (mode === "rename") {
    return (
      <NameForm
        label="Lecture title"
        maxLength={200}
        submitLabel="Save"
        initial={lecture.title}
        pending={rename.isPending}
        error={rename.error}
        onEdit={() => rename.reset()}
        onCancel={back}
        onSubmit={(title) =>
          title === lecture.title ? back() : rename.mutate({ id: lecture.id, title }, { onSuccess: back })
        }
      />
    );
  }

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="min-w-0 break-words font-serif text-2xl font-semibold tracking-tight">{lecture.title}</h1>
        <div className="flex shrink-0 gap-1">
          <Button ref={renameBtn} variant="ghost" aria-label="Rename lecture" onClick={() => setMode("rename")} className="!px-2">
            <Pencil aria-hidden className="size-4" />
          </Button>
          <Button ref={deleteBtn} variant="ghost" aria-label="Delete lecture" onClick={() => setMode("delete")} className="!px-2">
            <Trash2 aria-hidden className="size-4" />
          </Button>
        </div>
      </div>
      {mode === "delete" ? (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-sm bg-paper-2 px-4 py-2.5">
          <p role="alert" className="text-sm">
            Delete '{lecture.title}'? This can't be undone.
            {remove.error ? <span className="mt-1 block text-danger">{fieldMessage(remove.error)}</span> : null}
          </p>
          <div className="flex gap-2">
            <Button
              variant="danger"
              disabled={remove.isPending}
              onClick={() =>
                remove.mutate(
                  { id: lecture.id, subjectId: lecture.subject_id },
                  { onSuccess: () => navigate(`/library/subjects/${lecture.subject_id}`) },
                )
              }
            >
              Delete
            </Button>
            <Button autoFocus disabled={remove.isPending} onClick={back}>
              Cancel
            </Button>
          </div>
        </div>
      ) : null}
    </>
  );
}

export default function LecturePage() {
  const lectureId = Number(useParams().lectureId);
  const notice = (useLocation().state as { notice?: string } | null)?.notice;
  const lecture = useLecture(lectureId);
  const subject = useSubject(lecture.data?.subject_id);
  const ready = lecture.data?.status === "ready";
  const reading = useReading(lectureId, ready);
  const slides = useSlides(lectureId, ready, isJobActive(reading.data));
  const summary = useSummary(lectureId);
  const statusRegion = useRef<HTMLDivElement>(null);
  const { hash } = useLocation();
  const scrolledTo = useRef<string | null>(null);

  // A slide chip elsewhere links here as #slide-N; scroll there once the slides are on the page.
  useEffect(() => {
    if (!slides.data || !/^#slide-\d+$/.test(hash) || scrolledTo.current === hash) return;
    const el = document.getElementById(hash.slice(1));
    if (!el) return;
    scrolledTo.current = hash;
    el.scrollIntoView();
  }, [slides.data, hash]);

  if (lecture.error instanceof ApiError && lecture.error.status === 404) {
    return (
      <p className="text-sm">
        This lecture doesn't exist.{" "}
        <Link to="/library" className="text-accent underline">
          Back to Library
        </Link>
      </p>
    );
  }
  if (lecture.isError) return <ErrorNotice error={lecture.error} />;
  if (lecture.isPending) return <Spinner label="Loading lecture" />;

  const data = lecture.data;
  return (
    <>
      <Breadcrumb
        items={[
          { label: "Library", to: "/library" },
          { label: subject.data?.name ?? "Subject", to: `/library/subjects/${data.subject_id}` },
          { label: data.title },
        ]}
      />
      {notice ? (
        <p role="status" className="mb-3 rounded-sm border border-line bg-paper-2 px-3 py-2 text-sm">
          {notice}
        </p>
      ) : null}
      <div className="mb-6 border-b border-line pb-3">
        <LectureTitle lecture={data} />
        <div ref={statusRegion} tabIndex={-1} aria-live="polite" className="mt-2 outline-none focus-visible:ring-2 focus-visible:ring-accent">
          <LectureStatus lecture={data} />
        </div>
        {data.status === "ready" || data.status === "failed" ? (
          <div className="mt-3">
            <ReprocessButton lectureId={lectureId} onStarted={() => statusRegion.current?.focus()} />
          </div>
        ) : null}
      </div>

      {data.status === "ready" ? (
        <>
          <p className="text-sm">
            {plural(data.page_count, "slide", "slides")} · {data.needs_vision_count}{" "}
            {data.needs_vision_count === 1 ? "needs" : "need"} image reading
          </p>
          <p className="mt-1 mb-4 max-w-prose text-sm text-ink-muted">
            Slides that need image reading are mostly screenshots or diagrams, so their text is missing from cards and
            search until Claude reads them.
          </p>
          <ReadingPanel lectureId={lectureId} />
          <GeneratePanel
            lectureId={lectureId}
            subjectId={data.subject_id}
            lectureTitle={data.title}
            hasSummary={Boolean(summary.data)}
          />
          <SummaryView lectureId={lectureId} />
          {data.warnings.length > 0 ? (
            <details className="mb-4 rounded-sm border border-line px-3 py-2 text-sm">
              <summary className="cursor-pointer font-medium">Warnings ({data.warnings.length})</summary>
              <ul className="mt-2 list-disc space-y-1 pl-5">
                {data.warnings.map((w, i) => (
                  <li key={i}>{w.message}</li>
                ))}
              </ul>
            </details>
          ) : null}
          <h2 className="sr-only">Slides</h2>
          {slides.isPending ? <Spinner label="Loading slides" /> : null}
          {slides.isError ? <ErrorNotice error={slides.error} /> : null}
          {slides.data ? <SlideList lectureId={lectureId} slides={slides.data} /> : null}
        </>
      ) : null}
    </>
  );
}

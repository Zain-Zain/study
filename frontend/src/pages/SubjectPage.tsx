import { Plus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { Breadcrumb } from "../components/layout/Breadcrumb";
import { LectureStatus } from "../components/lectures/LectureStatus";
import { UploadButton } from "../components/lectures/UploadButton";
import { Button } from "../components/ui/Button";
import { NameForm } from "../components/ui/NameForm";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { Spinner } from "../components/ui/Spinner";
import { plural } from "../lib/plural";
import { ApiError } from "../services/api";
import { useCreateDeck, useDecks } from "../services/decks";
import { useLectures, useSubject } from "../services/lectures";
import { PageHeader } from "./PageHeader";

const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString(undefined, { dateStyle: "medium" });

function DecksSection({ subjectId }: { subjectId: number }) {
  const decks = useDecks(subjectId);
  const create = useCreateDeck(subjectId);
  const [adding, setAdding] = useState(false);

  const newBtn = useRef<HTMLButtonElement>(null);
  const refocus = useRef(false);

  useEffect(() => {
    if (adding || !refocus.current) return;
    newBtn.current?.focus();
    refocus.current = false;
  }, [adding]);

  function close() {
    refocus.current = true;
    setAdding(false);
    create.reset();
  }

  return (
    <section aria-labelledby="decks-heading" className="mt-10">
      <div className="mb-3 flex items-center justify-between gap-4">
        <h2 id="decks-heading" className="font-serif text-xl font-semibold">
          Decks
        </h2>
        {adding ? null : (
          <Button ref={newBtn} onClick={() => setAdding(true)}>
            <Plus aria-hidden className="size-4" />
            New deck
          </Button>
        )}
      </div>
      {adding ? (
        <div className="mb-4 rounded-sm border border-line bg-paper-2 px-4 py-3">
          <NameForm
            label="Deck name"
            maxLength={120}
            submitLabel="Create"
            pending={create.isPending}
            error={create.error}
            onEdit={() => create.reset()}
            onCancel={close}
            onSubmit={(name) => create.mutate(name, { onSuccess: close })}
          />
        </div>
      ) : null}
      {decks.isPending ? <Spinner label="Loading decks" /> : null}
      {decks.isError ? <ErrorNotice error={decks.error} /> : null}
      {decks.data && decks.data.length === 0 && !adding ? (
        <EmptyState title="No decks yet" body="Create a deck to collect flashcards from this subject's lectures." />
      ) : null}
      {decks.data && decks.data.length > 0 ? (
        <ul className="divide-y divide-line rounded-sm border border-line">
          {decks.data.map((deck) => (
            <li key={deck.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-3">
              <Link to={`/library/decks/${deck.id}`} className="break-words font-medium hover:text-accent hover:underline">
                {deck.name}
              </Link>
              <p className="text-sm text-ink-muted">
                {deck.counts.approved} approved · {plural(deck.counts.draft, "draft", "drafts")}
              </p>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}

export default function SubjectPage() {
  const subjectId = Number(useParams().subjectId);
  const subject = useSubject(subjectId);
  const lectures = useLectures(subjectId);

  if (subject.error instanceof ApiError && subject.error.status === 404) {
    return (
      <>
        <PageHeader title="Subject not found" />
        <p className="text-sm">
          This subject doesn't exist.{" "}
          <Link to="/library" className="text-accent underline">
            Back to Library
          </Link>
        </p>
      </>
    );
  }
  if (subject.isError) return <ErrorNotice error={subject.error} />;
  if (subject.isPending) return <Spinner label="Loading subject" />;

  return (
    <>
      <Breadcrumb items={[{ label: "Library", to: "/library" }, { label: subject.data.name }]} />
      <PageHeader title={subject.data.name}>
        <UploadButton subjectId={subjectId} />
      </PageHeader>

      {lectures.isPending ? <Spinner label="Loading lectures" /> : null}
      {lectures.isError ? <ErrorNotice error={lectures.error} /> : null}
      {lectures.data && lectures.data.length === 0 ? (
        <EmptyState title="No lectures yet. Upload a lecture PDF to get started." />
      ) : null}
      {lectures.data && lectures.data.length > 0 ? (
        <ul className="divide-y divide-line rounded-sm border border-line">
          {lectures.data.map((lecture) => (
            <li key={lecture.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3">
              <div className="min-w-0">
                <Link
                  to={`/library/lectures/${lecture.id}`}
                  className="break-words font-medium hover:text-accent hover:underline"
                >
                  {lecture.title}
                </Link>
                <p className="mt-0.5 text-sm text-ink-muted">
                  <span>{plural(lecture.page_count, "slide", "slides")}</span> · {formatDate(lecture.created_at)}
                </p>
              </div>
              <LectureStatus lecture={lecture} />
            </li>
          ))}
        </ul>
      ) : null}

      <DecksSection subjectId={subjectId} />
    </>
  );
}

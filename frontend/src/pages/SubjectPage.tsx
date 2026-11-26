import { Link, useParams } from "react-router";
import { Breadcrumb } from "../components/layout/Breadcrumb";
import { LectureStatus } from "../components/lectures/LectureStatus";
import { UploadButton } from "../components/lectures/UploadButton";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { Spinner } from "../components/ui/Spinner";
import { plural } from "../lib/plural";
import { ApiError } from "../services/api";
import { useLectures, useSubject } from "../services/lectures";
import { PageHeader } from "./PageHeader";

const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString(undefined, { dateStyle: "medium" });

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
    </>
  );
}

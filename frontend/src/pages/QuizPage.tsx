import { Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { fieldMessage } from "../components/ui/fieldMessage";
import { Spinner } from "../components/ui/Spinner";
import { plural } from "../lib/plural";
import { useDeleteQuiz, useQuizzes } from "../services/quizzes";
import type { QuizListItem } from "../types/api";
import { PageHeader } from "./PageHeader";

function QuizRow({
  quiz,
  confirming,
  onAsk,
  onCancel,
  onDelete,
  pending,
  error,
}: {
  quiz: QuizListItem;
  confirming: boolean;
  onAsk: () => void;
  onCancel: () => void;
  onDelete: () => void;
  pending: boolean;
  error: unknown;
}) {
  const deleteBtn = useRef<HTMLButtonElement>(null);
  const wasConfirming = useRef(false);
  useEffect(() => {
    if (wasConfirming.current && !confirming) deleteBtn.current?.focus();
    wasConfirming.current = confirming;
  }, [confirming]);

  return (
    <li className="px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <Link to={`/quiz/${quiz.id}`} className="text-base font-semibold underline-offset-3 decoration-line-strong hover:underline">
            {quiz.title}
          </Link>
          <p className="text-sm text-ink-muted">
            {quiz.lecture_title} · {plural(quiz.question_count, "question", "questions")} ·{" "}
            {quiz.last_score ? `${quiz.last_score.correct} / ${quiz.last_score.total}` : "Not taken yet"}
          </p>
        </div>
        <Button
          ref={deleteBtn}
          variant="ghost"
          aria-label={`Delete ${quiz.title}`}
          onClick={onAsk}
          className="!px-2"
        >
          <Trash2 aria-hidden className="size-4" />
        </Button>
      </div>
      {confirming ? (
        <div className="mt-2 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-line bg-paper-2 px-4 py-2.5">
          <p role="alert" className="text-sm">
            Delete '{quiz.title}'? This can't be undone.
            {error ? <span className="mt-1 block text-danger">{fieldMessage(error)}</span> : null}
          </p>
          <div className="flex gap-2">
            <Button variant="danger" disabled={pending} onClick={onDelete}>
              Delete
            </Button>
            <Button autoFocus disabled={pending} onClick={onCancel}>
              Cancel
            </Button>
          </div>
        </div>
      ) : null}
    </li>
  );
}

export default function QuizPage() {
  const quizzes = useQuizzes();
  const remove = useDeleteQuiz();
  const [confirmingId, setConfirmingId] = useState<number | null>(null);
  const [notice, setNotice] = useState("");
  const noticeRegion = useRef<HTMLDivElement>(null);

  return (
    <>
      <PageHeader title="Quiz" description="Quizzes you've made from your lectures, newest first." />
      <div ref={noticeRegion} tabIndex={-1} aria-live="polite" className="mb-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-accent">
        {notice}
      </div>
      {quizzes.isPending ? <Spinner label="Loading quizzes" /> : null}
      {quizzes.isError ? <ErrorNotice error={quizzes.error} /> : null}
      {quizzes.data && quizzes.data.length === 0 ? (
        <EmptyState title="No quizzes yet. Make one from a lecture page." />
      ) : null}
      {quizzes.data && quizzes.data.length > 0 ? (
        <ul className="divide-y divide-line panel">
          {quizzes.data.map((quiz) => (
            <QuizRow
              key={quiz.id}
              quiz={quiz}
              confirming={confirmingId === quiz.id}
              onAsk={() => {
                remove.reset();
                setConfirmingId(quiz.id);
              }}
              onCancel={() => {
                remove.reset();
                setConfirmingId(null);
              }}
              pending={remove.isPending}
              error={confirmingId === quiz.id ? remove.error : null}
              onDelete={() =>
                remove.mutate(quiz.id, {
                  onSuccess: () => {
                    setConfirmingId(null);
                    setNotice(`Deleted '${quiz.title}'.`);
                    noticeRegion.current?.focus(); // the row, and its Delete button, is gone
                  },
                })
              }
            />
          ))}
        </ul>
      ) : null}
    </>
  );
}

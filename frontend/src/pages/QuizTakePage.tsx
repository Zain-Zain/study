import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { SlideChips } from "../components/cards/SlideChips";
import { Breadcrumb } from "../components/layout/Breadcrumb";
import { Button } from "../components/ui/Button";
import { ErrorNotice } from "../components/ui/ErrorNotice";
import { Spinner } from "../components/ui/Spinner";
import { ApiError } from "../services/api";
import { useAnswer, useQuiz } from "../services/quizzes";
import type { AnswerResult } from "../types/api";

/** Text fields keep their keys. Radios and buttons don't, since 1-4 and Enter are how you answer. */
function isTyping(target: EventTarget | null) {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable || target.tagName === "TEXTAREA" || target.tagName === "SELECT") return true;
  if (target instanceof HTMLInputElement) return !["radio", "checkbox", "button", "submit"].includes(target.type);
  return false;
}

export default function QuizTakePage() {
  const quizId = Number(useParams().quizId);
  const client = useQueryClient();
  const quiz = useQuiz(quizId);
  const answer = useAnswer(quizId);
  const [index, setIndex] = useState(0);
  const [chosen, setChosen] = useState<number | null>(null);
  const [result, setResult] = useState<AnswerResult | null>(null);
  const [correct, setCorrect] = useState(0);
  const [finished, setFinished] = useState(false);
  const stem = useRef<HTMLHeadingElement>(null);
  const feedback = useRef<HTMLDivElement>(null);
  const score = useRef<HTMLDivElement>(null);
  const focusStem = useRef(false);

  const questions = quiz.data?.questions ?? [];
  const total = questions.length;
  const question = questions[index];
  const last = index === total - 1;

  useEffect(() => {
    if (result) feedback.current?.focus();
  }, [result]);

  useEffect(() => {
    if (finished) score.current?.focus();
  }, [finished]);

  useEffect(() => {
    if (focusStem.current && question) {
      focusStem.current = false;
      stem.current?.focus();
    }
  }, [index, question, finished]);

  function check() {
    if (!question || chosen === null || result || answer.isPending) return;
    answer.mutate(
      { questionId: question.id, chosen },
      {
        onSuccess: (res) => {
          setResult(res);
          if (res.correct) setCorrect((n) => n + 1);
        },
      },
    );
  }

  function next() {
    if (!result) return;
    setResult(null);
    setChosen(null);
    answer.reset();
    if (last) {
      setFinished(true);
      void client.invalidateQueries({ queryKey: ["quizzes"] });
    } else {
      focusStem.current = true;
      setIndex(index + 1);
    }
  }

  function restart() {
    setIndex(0);
    setChosen(null);
    setResult(null);
    setCorrect(0);
    setFinished(false);
    answer.reset();
    focusStem.current = true;
  }

  const onKey = (e: KeyboardEvent) => {
    if (finished || !question || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
    if (isTyping(e.target) || e.repeat) return;
    if (!result && /^[1-4]$/.test(e.key)) {
      const n = Number(e.key) - 1;
      if (n < question.options.length) setChosen(n);
    } else if (e.key === "Enter") {
      // A focused button or link already does its own thing on Enter.
      if (e.target instanceof HTMLElement && ["BUTTON", "A"].includes(e.target.tagName)) return;
      e.preventDefault();
      if (result) next();
      else check();
    }
  };
  // Re-subscribed every render so the handler always sees the current question.
  useEffect(() => {
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (quiz.error instanceof ApiError && quiz.error.status === 404) {
    return (
      <p className="text-sm">
        This quiz doesn't exist.{" "}
        <Link to="/quiz" className="text-accent underline">
          Back to quizzes
        </Link>
      </p>
    );
  }
  if (quiz.isError) return <ErrorNotice error={quiz.error} />;
  if (quiz.isPending) return <Spinner label="Loading quiz" />;

  const data = quiz.data;
  const crumbs = (
    <Breadcrumb items={[{ label: "Quiz", to: "/quiz" }, { label: data.title }]} />
  );

  if (total === 0) {
    return (
      <>
        {crumbs}
        <h1 className="font-serif text-2xl font-semibold tracking-tight">{data.title}</h1>
        <p className="mt-3 text-sm">
          This quiz has no questions.{" "}
          <Link to="/quiz" className="text-accent underline">
            Back to quizzes
          </Link>
        </p>
      </>
    );
  }

  if (finished) {
    return (
      <>
        {crumbs}
        <h1 className="font-serif text-2xl font-semibold tracking-tight">{data.title}</h1>
        <div
          ref={score}
          tabIndex={-1}
          aria-live="polite"
          className="mt-4 outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <p className="font-serif text-xl font-semibold">
            Score {correct} / {total}
          </p>
        </div>
        <div className="mt-4 flex gap-2">
          <Button variant="primary" onClick={restart}>
            Try again
          </Button>
          <Link
            to="/quiz"
            className="inline-flex min-h-8 items-center rounded-sm border border-line bg-paper px-3 text-sm font-medium hover:bg-paper-2"
          >
            Back to quizzes
          </Link>
        </div>
      </>
    );
  }

  return (
    <>
      {crumbs}
      <p className="text-sm text-ink-muted">
        Question {index + 1} of {total}
      </p>
      <h1
        ref={stem}
        id="quiz-stem"
        tabIndex={-1}
        className="mt-1 max-w-prose whitespace-pre-wrap break-words font-serif text-xl font-semibold outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        {question.stem}
      </h1>
      <div role="radiogroup" aria-labelledby="quiz-stem" className="mt-4 max-w-prose space-y-2">
        {question.options.map((option, i) => {
          const isCorrect = result?.correct_index === i;
          const isWrongPick = result && !result.correct && chosen === i;
          return (
            <label
              key={i}
              className={`flex items-start gap-3 rounded-sm border px-3 py-2 ${
                isCorrect ? "border-accent bg-accent/10" : isWrongPick ? "border-danger bg-paper-2" : "border-line"
              } ${result ? "" : "cursor-pointer hover:bg-paper-2"}`}
            >
              <input
                type="radio"
                name="option"
                className="mt-1.5"
                checked={chosen === i}
                disabled={result !== null}
                onChange={() => setChosen(i)}
              />
              <span className="min-w-0 flex-1 font-serif text-base">
                <span className="mr-1 font-mono text-sm text-ink-muted">
                  {i + 1}.
                </span>
                {option}
              </span>
              {isCorrect ? <span className="text-sm font-medium text-accent">Correct</span> : null}
              {isWrongPick ? <span className="text-sm font-medium text-danger">Your answer</span> : null}
            </label>
          );
        })}
      </div>
      {!result ? <p className="mt-3 text-xs text-ink-muted">Press 1 to 4 to choose, Enter to check.</p> : null}
      {answer.isError ? (
        <div className="mt-3">
          <ErrorNotice error={answer.error} />
        </div>
      ) : null}
      {result ? (
        <div
          ref={feedback}
          tabIndex={-1}
          aria-live="polite"
          className="mt-4 max-w-prose rounded-sm border border-line bg-paper-2 px-4 py-3 outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <p className="font-medium">
            {result.correct ? "Correct." : `Not quite. The correct answer is ${result.correct_index + 1}.`}
          </p>
          <p className="mt-1 font-serif text-base">{result.explanation}</p>
          <div className="mt-2">
            <SlideChips lectureId={data.lecture_id} slides={result.source_slides} />
          </div>
        </div>
      ) : null}
      <div className="mt-4">
        {result ? (
          <Button variant="primary" onClick={next}>
            {last ? "See score" : "Next"}
          </Button>
        ) : (
          <Button variant="primary" disabled={chosen === null || answer.isPending} onClick={check}>
            Check
          </Button>
        )}
      </div>
    </>
  );
}

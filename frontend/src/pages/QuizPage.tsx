import { EmptyState } from "../components/ui/EmptyState";
import { PageHeader } from "./PageHeader";

export default function QuizPage() {
  return (
    <>
      <PageHeader title="Quiz" />
      <EmptyState title="Not built yet" body="Quizzes arrive in Phase 5." />
    </>
  );
}

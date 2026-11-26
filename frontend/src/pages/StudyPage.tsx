import { EmptyState } from "../components/ui/EmptyState";
import { PageHeader } from "./PageHeader";

export default function StudyPage() {
  return (
    <>
      <PageHeader title="Study" />
      <EmptyState title="Not built yet" body="Flashcard study arrives in Phase 6." />
    </>
  );
}

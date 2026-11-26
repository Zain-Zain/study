import { EmptyState } from "../components/ui/EmptyState";
import { PageHeader } from "./PageHeader";

export default function AssistantPage() {
  return (
    <>
      <PageHeader title="Assistant" />
      <EmptyState title="Not built yet" body="The study assistant arrives in Phase 7." />
    </>
  );
}

import { EmptyState } from "../components/ui/EmptyState";
import { PageHeader } from "./PageHeader";

export default function UsagePage() {
  return (
    <>
      <PageHeader title="Usage" />
      <EmptyState title="Not built yet" body="AI usage tracking arrives in Phase 4." />
    </>
  );
}

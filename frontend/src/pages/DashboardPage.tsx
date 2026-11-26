import { EmptyState } from "../components/ui/EmptyState";
import { PageHeader } from "./PageHeader";

export default function DashboardPage() {
  return (
    <>
      <PageHeader title="Dashboard" />
      <EmptyState title="Not built yet" body="The dashboard arrives in Phase 6, once there is study activity to summarise." />
    </>
  );
}

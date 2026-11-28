import { Link } from "react-router";
import { EmptyState } from "../components/ui/EmptyState";
import { PageHeader } from "./PageHeader";

export default function NotFoundPage() {
  return (
    <>
      <PageHeader title="Page not found" />
      <EmptyState
        title="Nothing here"
        body="That address doesn't match any page."
        action={
          <Link to="/library" className="link text-sm font-medium">
            Go to the Library
          </Link>
        }
      />
    </>
  );
}

import { ApiError } from "../../services/api";

export function ErrorNotice({ error }: { error: unknown }) {
  const isNetwork = error instanceof ApiError && error.code === "network_error" && import.meta.env.DEV;
  const message = error instanceof Error ? error.message : "Something went wrong.";
  return (
    <div role="alert" className="rounded-lg border border-danger/30 bg-danger/5 px-4 py-3 text-sm">
      {isNetwork ? (
        <>
          <p className="font-medium text-danger">Can't reach the server</p>
          <p className="mt-1 text-ink-muted">Start the backend from the backend folder:</p>
          <code className="mt-2 block overflow-x-auto rounded-sm border border-line bg-paper px-2.5 py-1.5 font-mono text-xs">
            .venv/bin/uvicorn app.main:app --reload --port 8000
          </code>
        </>
      ) : (
        <p className="text-danger">{message}</p>
      )}
    </div>
  );
}

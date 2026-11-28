import { RotateCw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useReprocess } from "../../services/lectures";
import { Button } from "../ui/Button";
import { ErrorNotice } from "../ui/ErrorNotice";

export function ReprocessButton({ lectureId, onStarted }: { lectureId: number; onStarted?: () => void }) {
  const [confirming, setConfirming] = useState(false);
  const reprocess = useReprocess(lectureId);
  const button = useRef<HTMLButtonElement>(null);
  const refocus = useRef(false);

  useEffect(() => {
    if (!confirming && refocus.current) {
      refocus.current = false;
      button.current?.focus();
    }
  }, [confirming]);

  function close() {
    refocus.current = true;
    setConfirming(false);
    reprocess.reset();
  }

  if (!confirming) {
    return (
      <Button ref={button} onClick={() => setConfirming(true)}>
        <RotateCw aria-hidden className="size-4" />
        Process again
      </Button>
    );
  }
  return (
    <div
      className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-line bg-paper-2 px-4 py-2.5"
      onKeyDown={(e) => {
        if (e.key === "Escape") close();
      }}
    >
      <p className="text-sm">
        Extract the text and pictures again? Readings by Claude are kept and cost nothing to restore.
      </p>
      <div className="flex gap-2">
        <Button
          variant="primary"
          disabled={reprocess.isPending}
          onClick={() => {
            // mutateAsync, not mutate's per-call onSuccess: the refetched lecture unmounts this
            // button before that callback would run, and focus would be lost.
            reprocess
              .mutateAsync()
              .then(() => {
                onStarted?.();
                setConfirming(false);
              })
              .catch(() => {}); // shown through reprocess.isError
          }}
        >
          Confirm
        </Button>
        <Button autoFocus disabled={reprocess.isPending} onClick={close}>
          Cancel
        </Button>
      </div>
      {reprocess.isError ? (
        <div className="basis-full">
          <ErrorNotice error={reprocess.error} />
        </div>
      ) : null}
    </div>
  );
}

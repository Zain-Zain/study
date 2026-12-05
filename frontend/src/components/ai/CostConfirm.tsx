import type { ReactNode, RefObject } from "react";
import { Button } from "../ui/Button";
import { overBudget, tooBigMessage } from "./budget";

interface Props {
  message: ReactNode;
  worstCaseUsd: string;
  remainingUsd: string;
  onConfirm: () => void;
  onCancel: () => void;
  pending?: boolean;
  // only disables confirm, e.g. while the estimate is stale
  confirmDisabled?: boolean;
  confirmLabel?: string;
  // gets focus after confirming since the confirm button disappears
  statusRef: RefObject<HTMLElement | null>;
  tooBigText?: string;
  tooBigId?: string;
}

export function CostConfirm({
  message,
  worstCaseUsd,
  remainingUsd,
  onConfirm,
  onCancel,
  pending = false,
  confirmDisabled = false,
  confirmLabel = "Confirm",
  statusRef,
  tooBigText,
  tooBigId,
}: Props) {
  const tooBig = overBudget(worstCaseUsd, remainingUsd);
  return (
    <div
      className="mt-3 flex flex-wrap items-center justify-between gap-3"
      onKeyDown={(e) => {
        if (e.key === "Escape" && !pending) onCancel();
      }}
    >
      <div className="text-sm">
        <p>{message}</p>
        {tooBig ? (
          <p id={tooBigId} className="mt-1 text-danger">
            {tooBigText ?? tooBigMessage(worstCaseUsd, remainingUsd)}
          </p>
        ) : null}
      </div>
      <div className="flex gap-2">
        <Button
          variant="primary"
          disabled={pending || tooBig || confirmDisabled}
          onClick={() => {
            onConfirm();
            statusRef.current?.focus();
          }}
        >
          {confirmLabel}
        </Button>
        <Button autoFocus disabled={pending} onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

import type { ReactNode, RefObject } from "react";
import { Button } from "../ui/Button";
import { overBudget, tooBigMessage } from "./budget";

interface Props {
  /** The question, usually with the estimate in it. */
  message: ReactNode;
  worstCaseUsd: string;
  remainingUsd: string;
  onConfirm: () => void;
  onCancel: () => void;
  pending?: boolean;
  /** Disables Confirm only, for example while the estimate is out of date. */
  confirmDisabled?: boolean;
  confirmLabel?: string;
  /** The caller's status region. It takes focus after confirming, since the Confirm button goes away. */
  statusRef: RefObject<HTMLElement | null>;
  /** Overrides the over-budget wording. */
  tooBigText?: string;
  /** Id for the over-budget text, so a button can point at it. */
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

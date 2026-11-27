import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef } from "react";
import { describe, expect, it, vi } from "vitest";
import { CostConfirm } from "./CostConfirm";

function setup(over: Partial<Parameters<typeof CostConfirm>[0]> = {}) {
  const onConfirm = vi.fn();
  const onCancel = vi.fn();
  const statusRef = createRef<HTMLDivElement>();
  render(
    <>
      <div ref={statusRef} tabIndex={-1} data-testid="status" />
      <CostConfirm
        message="Make 20 cards for about $0.04?"
        worstCaseUsd="0.2"
        remainingUsd="4.5"
        onConfirm={onConfirm}
        onCancel={onCancel}
        statusRef={statusRef}
        {...over}
      />
    </>,
  );
  return { onConfirm, onCancel };
}

describe("CostConfirm", () => {
  it("shows the message, with Cancel focused first", () => {
    setup();
    expect(screen.getByText("Make 20 cards for about $0.04?")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus();
    expect(screen.getByRole("button", { name: "Confirm" })).toBeEnabled();
  });

  it("confirms and moves focus to the status region", async () => {
    const { onConfirm } = setup({ confirmLabel: "Go" });
    await userEvent.click(screen.getByRole("button", { name: "Go" }));
    expect(onConfirm).toHaveBeenCalledOnce();
    expect(screen.getByTestId("status")).toHaveFocus();
  });

  it("is disabled, with the reason, when the worst case is more than what's left", () => {
    setup({ worstCaseUsd: "0.6", remainingUsd: "0.5" });
    expect(screen.getByRole("button", { name: "Confirm" })).toBeDisabled();
    expect(screen.getByText("This could cost up to $0.60, more than the $0.50 left this month.")).toBeInTheDocument();
  });

  it("Escape cancels, unless it is pending", async () => {
    const user = userEvent.setup();
    const { onCancel } = setup();
    await user.keyboard("{Escape}");
    expect(onCancel).toHaveBeenCalledOnce();
  });

  it("ignores Escape while pending", async () => {
    const { onCancel } = setup({ pending: true });
    screen.getByRole("button", { name: "Confirm" }).focus();
    await userEvent.keyboard("{Escape}");
    expect(onCancel).not.toHaveBeenCalled();
  });
});

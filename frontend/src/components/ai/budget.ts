import { formatUsd } from "../../lib/money";

/** True when the worst case would not fit in what's left this month. Starting a job checks the worst case. */
export const overBudget = (worstCaseUsd: string, remainingUsd: string) => Number(worstCaseUsd) > Number(remainingUsd);

export function tooBigMessage(worstCaseUsd: string, remainingUsd: string) {
  return `This could cost up to ${formatUsd(worstCaseUsd)}, more than the ${formatUsd(remainingUsd)} left this month.`;
}

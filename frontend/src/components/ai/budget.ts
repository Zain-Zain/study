import { formatUsd } from "../../lib/money";

// starting a job checks the worst case, so compare that
export const overBudget = (worstCaseUsd: string, remainingUsd: string) => Number(worstCaseUsd) > Number(remainingUsd);

export function tooBigMessage(worstCaseUsd: string, remainingUsd: string) {
  return `This could cost up to ${formatUsd(worstCaseUsd)}, more than the ${formatUsd(remainingUsd)} left this month.`;
}

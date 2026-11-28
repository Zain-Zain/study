import type { Dashboard } from "../types/api";

/** One study action is a card review or a quiz question answered. */
export const actions = (d: Dashboard["activity"][number]) => d.reviews + d.quiz_answers;

/** 0 for nothing, then 1-4 by share of the busiest day. */
export function level(count: number, max: number) {
  if (count <= 0 || max <= 0) return 0;
  return Math.min(4, Math.ceil((count / max) * 4));
}

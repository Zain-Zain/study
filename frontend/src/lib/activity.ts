import type { Dashboard } from "../types/api";

// a review or an answered quiz question
export const actions = (d: Dashboard["activity"][number]) => d.reviews + d.quiz_answers;

// 0 = nothing, 1-4 relative to the busiest day
export function level(count: number, max: number) {
  if (count <= 0 || max <= 0) return 0;
  return Math.min(4, Math.ceil((count / max) * 4));
}

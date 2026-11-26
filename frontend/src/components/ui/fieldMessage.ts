import { ApiError } from "../../services/api";

export function fieldMessage(error: unknown): string | null {
  if (!error) return null;
  if (error instanceof ApiError) return error.fields?.name ?? error.fields?.title ?? error.message;
  return "Something went wrong. Try again.";
}

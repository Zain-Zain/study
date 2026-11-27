import { useQuery } from "@tanstack/react-query";
import type { Health } from "../types/api";
import { apiFetch } from "./api";

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => apiFetch<Health>("/health", { signal }),
  });
}

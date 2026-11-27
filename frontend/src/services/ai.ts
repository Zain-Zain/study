import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { AiStatus, Reading, Usage } from "../types/api";
import { apiFetch } from "./api";
import { POLL_MS } from "./lectures";

export const isJobActive = (reading: Reading | undefined) =>
  reading?.job?.status === "queued" || reading?.job?.status === "running";

export function useAiStatus() {
  return useQuery({
    queryKey: ["ai-status"],
    queryFn: ({ signal }) => apiFetch<AiStatus>("/ai/status", { signal }),
  });
}

export function useUsage(month: string) {
  return useQuery({
    queryKey: ["usage", month],
    queryFn: ({ signal }) => apiFetch<Usage>(`/usage?month=${month}`, { signal }),
  });
}

export function useReading(lectureId: number, enabled = true) {
  return useQuery({
    queryKey: ["reading", lectureId],
    queryFn: ({ signal }) => apiFetch<Reading>(`/lectures/${lectureId}/reading`, { signal }),
    enabled,
    refetchInterval: (query) => (isJobActive(query.state.data) ? POLL_MS : false),
  });
}

export function useStartReading(lectureId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<Reading>(`/lectures/${lectureId}/reading`, { method: "POST" }),
    onSuccess: (reading) => {
      client.setQueryData(["reading", lectureId], reading);
      return client.invalidateQueries({ queryKey: ["ai-status"] });
    },
  });
}

export const AI_NOT_CONFIGURED =
  "Reading image slides needs an Anthropic API key. Add ANTHROPIC_API_KEY to backend/.env and restart the backend.";

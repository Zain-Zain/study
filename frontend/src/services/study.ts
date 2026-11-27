import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { browserTimeZone } from "../lib/timezone";
import type { Dashboard, ReviewResult, StudyQueue, StudySettings } from "../types/api";
import { apiFetch } from "./api";

export function useDashboard() {
  const tz = browserTimeZone();
  return useQuery({
    queryKey: ["dashboard", tz],
    queryFn: ({ signal }) => apiFetch<Dashboard>(`/dashboard?${new URLSearchParams({ tz })}`, { signal }),
  });
}

/** The queue is a snapshot: it is fetched on mount and never refetched behind the session's back. */
export function useStudyQueue(deckId?: number, options: { enabled?: boolean } = {}) {
  const tz = browserTimeZone();
  return useQuery({
    queryKey: ["study-queue", deckId ?? "all", tz],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams();
      if (deckId !== undefined) params.set("deck_id", String(deckId));
      params.set("tz", tz);
      return apiFetch<StudyQueue>(`/study/queue?${params}`, { signal });
    },
    enabled: options.enabled ?? true,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnMount: "always",
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
}

export function useReview() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ cardId, rating, responseMs }: { cardId: number; rating: number; responseMs: number }) =>
      apiFetch<ReviewResult>(`/cards/${cardId}/review`, {
        method: "POST",
        body: JSON.stringify({ rating, response_ms: responseMs }),
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["dashboard"] }),
  });
}

export function useUndoReview() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (reviewId: number) => apiFetch<{ card_id: number }>(`/reviews/${reviewId}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["dashboard"] }),
  });
}

export function useStudySettings() {
  return useQuery({
    queryKey: ["study-settings"],
    queryFn: ({ signal }) => apiFetch<StudySettings>("/settings/study", { signal }),
  });
}

export function useUpdateStudySettings() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: StudySettings) =>
      apiFetch<StudySettings>("/settings/study", { method: "PATCH", body: JSON.stringify(body) }),
    onSuccess: (data) => {
      client.setQueryData(["study-settings"], data);
      return client.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

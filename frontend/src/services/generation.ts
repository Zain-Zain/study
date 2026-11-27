import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { GenerationEstimate, GenerationJob, GenerationKind, Summary } from "../types/api";
import { ApiError, apiFetch } from "./api";
import { POLL_MS } from "./lectures";

export const isGenerationActive = (job: GenerationJob | null | undefined) =>
  job?.status === "queued" || job?.status === "running";

export type GenerationParams = Record<string, string | number>;

const search = (params: GenerationParams) =>
  Object.keys(params).length ? `?${new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)]))}` : "";

export function useEstimate(lectureId: number, kind: GenerationKind, params: GenerationParams, enabled: boolean) {
  return useQuery({
    queryKey: ["generate", lectureId, kind, params],
    queryFn: ({ signal }) =>
      apiFetch<GenerationEstimate>(`/lectures/${lectureId}/generate/${kind}${search(params)}`, { signal }),
    enabled,
    placeholderData: keepPreviousData,
    refetchInterval: (query) => (isGenerationActive(query.state.data?.job) ? POLL_MS : false),
  });
}

export function useStartGeneration(lectureId: number, kind: GenerationKind, params: GenerationParams) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      apiFetch<GenerationEstimate>(`/lectures/${lectureId}/generate/${kind}`, {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: (estimate) => {
      client.setQueryData(["generate", lectureId, kind, params], estimate);
      return client.invalidateQueries({ queryKey: ["generate", lectureId] });
    },
  });
}

export function useSummary(lectureId: number) {
  return useQuery({
    queryKey: ["summary", lectureId],
    queryFn: async ({ signal }) => {
      try {
        return await apiFetch<Summary>(`/lectures/${lectureId}/summary`, { signal });
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) return null;
        throw error;
      }
    },
  });
}

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Health, Subject } from "../types/api";
import { apiFetch } from "./api";

const SUBJECTS_KEY = ["subjects"] as const;

export function useSubjects() {
  return useQuery({
    queryKey: SUBJECTS_KEY,
    queryFn: ({ signal }) => apiFetch<Subject[]>("/subjects", { signal }),
  });
}

export function useCreateSubject() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (name: string) =>
      apiFetch<Subject>("/subjects", { method: "POST", body: JSON.stringify({ name }) }),
    onSuccess: () => client.invalidateQueries({ queryKey: SUBJECTS_KEY }),
  });
}

export function useRenameSubject() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) =>
      apiFetch<Subject>(`/subjects/${id}`, { method: "PATCH", body: JSON.stringify({ name }) }),
    onSuccess: () => client.invalidateQueries({ queryKey: SUBJECTS_KEY }),
  });
}

export function useDeleteSubject() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => apiFetch<void>(`/subjects/${id}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: SUBJECTS_KEY }),
  });
}

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => apiFetch<Health>("/health", { signal }),
  });
}

import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Conversation, ConversationDetail, Lecture } from "../types/api";
import { apiFetch } from "./api";
import { useSubjects } from "./subjects";

export function useConversations() {
  return useQuery({
    queryKey: ["conversations"],
    queryFn: ({ signal }) => apiFetch<Conversation[]>("/assistant/conversations", { signal }),
  });
}

export function useConversation(id: number | undefined) {
  return useQuery({
    queryKey: ["conversation", id],
    queryFn: ({ signal }) => apiFetch<ConversationDetail>(`/assistant/conversations/${id}`, { signal }),
    enabled: id !== undefined,
  });
}

export function useCreateConversation() {
  return useMutation({
    mutationFn: (body: { title?: string; subject_id?: number; lecture_id?: number }) =>
      apiFetch<Conversation>("/assistant/conversations", { method: "POST", body: JSON.stringify(body) }),
  });
}

export function useDeleteConversation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => apiFetch<void>(`/assistant/conversations/${id}`, { method: "DELETE" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["conversations"] }),
  });
}

/** Every lecture, grouped by subject, for the scope select. */
export function useAllLectures() {
  const subjects = useSubjects();
  const lectures = useQueries({
    queries: (subjects.data ?? []).map((s) => ({
      queryKey: ["lectures", s.id],
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        apiFetch<Lecture[]>(`/subjects/${s.id}/lectures`, { signal }),
    })),
  });
  return (subjects.data ?? []).map((subject, i) => ({ subject, lectures: lectures[i]?.data ?? [] }));
}

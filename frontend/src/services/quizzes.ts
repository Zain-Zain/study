import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { AnswerResult, Quiz, QuizListItem } from "../types/api";
import { apiFetch } from "./api";

export function useQuizzes() {
  return useQuery({
    queryKey: ["quizzes"],
    queryFn: ({ signal }) => apiFetch<QuizListItem[]>("/quizzes", { signal }),
  });
}

export function useQuiz(id: number) {
  return useQuery({
    queryKey: ["quiz", id],
    queryFn: ({ signal }) => apiFetch<Quiz>(`/quizzes/${id}`, { signal }),
  });
}

export function useAnswer(quizId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ questionId, chosen }: { questionId: number; chosen: number }) =>
      apiFetch<AnswerResult>(`/quizzes/${quizId}/questions/${questionId}/answer`, {
        method: "POST",
        body: JSON.stringify({ chosen_index: chosen }),
      }),
    // answers count towards the dashboard's activity grid
    onSuccess: () => client.invalidateQueries({ queryKey: ["dashboard"] }),
  });
}

export function useDeleteQuiz() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => apiFetch<void>(`/quizzes/${id}`, { method: "DELETE" }),
    onSuccess: (_d, id) => {
      client.removeQueries({ queryKey: ["quiz", id] });
      return client.invalidateQueries({ queryKey: ["quizzes"] });
    },
  });
}

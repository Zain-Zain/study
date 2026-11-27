import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Lecture, LectureDetail, LectureUpload, Slide, Subject } from "../types/api";
import { apiFetch } from "./api";

export const POLL_MS = 1000;

const isActive = (lecture: Pick<Lecture, "status">) =>
  lecture.status === "queued" || lecture.status === "processing";

export function useSubject(id: number | undefined) {
  return useQuery({
    queryKey: ["subject", id],
    queryFn: ({ signal }) => apiFetch<Subject>(`/subjects/${id}`, { signal }),
    enabled: id !== undefined,
  });
}

export function useLectures(subjectId: number) {
  return useQuery({
    queryKey: ["lectures", subjectId],
    queryFn: ({ signal }) => apiFetch<Lecture[]>(`/subjects/${subjectId}/lectures`, { signal }),
    refetchInterval: (query) => (query.state.data?.some(isActive) ? POLL_MS : false),
  });
}

export function useLecture(id: number) {
  return useQuery({
    queryKey: ["lecture", id],
    queryFn: ({ signal }) => apiFetch<LectureDetail>(`/lectures/${id}`, { signal }),
    refetchInterval: (query) => (query.state.data && isActive(query.state.data) ? POLL_MS : false),
  });
}

export function useSlides(id: number, enabled: boolean, poll = false) {
  return useQuery({
    queryKey: ["slides", id],
    queryFn: ({ signal }) => apiFetch<Slide[]>(`/lectures/${id}/slides`, { signal }),
    enabled,
    refetchInterval: poll ? POLL_MS : false,
  });
}

export function useUploadLecture(subjectId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => {
      const body = new FormData();
      body.append("file", file);
      return apiFetch<LectureUpload>(`/subjects/${subjectId}/lectures`, { method: "POST", body });
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ["lectures", subjectId] }),
  });
}

export function useRenameLecture() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, title }: { id: number; title: string }) =>
      apiFetch<Lecture>(`/lectures/${id}`, { method: "PATCH", body: JSON.stringify({ title }) }),
    onSuccess: (lecture) =>
      Promise.all([
        client.invalidateQueries({ queryKey: ["lecture", lecture.id] }),
        client.invalidateQueries({ queryKey: ["lectures", lecture.subject_id] }),
      ]),
  });
}

export function useDeleteLecture() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id }: { id: number; subjectId: number }) =>
      apiFetch<void>(`/lectures/${id}`, { method: "DELETE" }),
    onSuccess: (_data, { subjectId }) =>
      client.invalidateQueries({ queryKey: ["lectures", subjectId] }),
  });
}

export function useReprocess(id: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<Lecture>(`/lectures/${id}/reprocess`, { method: "POST" }),
    onSuccess: (lecture) =>
      Promise.all([
        client.invalidateQueries({ queryKey: ["lecture", id] }),
        client.invalidateQueries({ queryKey: ["slides", id] }),
        client.invalidateQueries({ queryKey: ["reading", id] }),
        client.invalidateQueries({ queryKey: ["lectures", lecture.subject_id] }),
      ]),
  });
}

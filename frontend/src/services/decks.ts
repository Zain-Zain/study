import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import type { Card, CardInput, CardStatus, Deck } from "../types/api";
import { apiFetch } from "./api";

export function useDecks(subjectId: number) {
  return useQuery({
    queryKey: ["decks", subjectId],
    queryFn: ({ signal }) => apiFetch<Deck[]>(`/subjects/${subjectId}/decks`, { signal }),
  });
}

export function useDeck(id: number) {
  return useQuery({
    queryKey: ["deck", id],
    queryFn: ({ signal }) => apiFetch<Deck>(`/decks/${id}`, { signal }),
  });
}

export function useCards(deckId: number, status: CardStatus) {
  return useQuery({
    queryKey: ["cards", deckId, status],
    queryFn: ({ signal }) => apiFetch<Card[]>(`/decks/${deckId}/cards?status=${status}`, { signal }),
  });
}

function invalidateDeck(client: QueryClient, deckId: number) {
  return Promise.all([
    client.invalidateQueries({ queryKey: ["cards", deckId] }),
    client.invalidateQueries({ queryKey: ["deck", deckId] }),
    client.invalidateQueries({ queryKey: ["decks"] }),
  ]);
}

export function useCreateDeck(subjectId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (name: string) =>
      apiFetch<Deck>(`/subjects/${subjectId}/decks`, { method: "POST", body: JSON.stringify({ name }) }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["decks", subjectId] }),
  });
}

export function useRenameDeck() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) =>
      apiFetch<Deck>(`/decks/${id}`, { method: "PATCH", body: JSON.stringify({ name }) }),
    onSuccess: (deck) => invalidateDeck(client, deck.id),
  });
}

export function useDeleteDeck() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id }: { id: number; subjectId: number }) =>
      apiFetch<void>(`/decks/${id}`, { method: "DELETE" }),
    onSuccess: (_data, { id, subjectId }) => {
      client.removeQueries({ queryKey: ["deck", id] });
      client.removeQueries({ queryKey: ["cards", id] });
      return client.invalidateQueries({ queryKey: ["decks", subjectId] });
    },
  });
}

export function useCreateCard(deckId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: CardInput) =>
      apiFetch<Card>(`/decks/${deckId}/cards`, { method: "POST", body: JSON.stringify(input) }),
    onSuccess: () => invalidateDeck(client, deckId),
  });
}

export function useUpdateCard(deckId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...patch }: { id: number } & Partial<CardInput> & { status?: CardStatus }) =>
      apiFetch<Card>(`/cards/${id}`, { method: "PATCH", body: JSON.stringify(patch) }),
    onSuccess: () => invalidateDeck(client, deckId),
  });
}

export function useApproveSupported(deckId: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiFetch<{ approved: number }>(`/decks/${deckId}/cards/approve`, {
        method: "POST",
        body: JSON.stringify({ supported_drafts: true }),
      }),
    onSuccess: () => invalidateDeck(client, deckId),
  });
}

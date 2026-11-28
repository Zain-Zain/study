import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { ApiError, apiFetch } from "./api";
import { fieldMessage } from "../components/ui/fieldMessage";

export interface Me {
  id: number;
  email: string | null;
  auth_mode: "local" | "password";
}

export const ME_KEY = ["me"] as const;

/** The signed-in user, or null when the server says 401. */
export function useMe() {
  return useQuery({
    queryKey: ME_KEY,
    queryFn: async (): Promise<Me | null> => {
      try {
        return await apiFetch<Me>("/auth/me");
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }
    },
    retry: false,
    staleTime: Infinity,
  });
}

/** Set on login/signup so the heads-up popup shows until answered. */
export const WELCOME_KEY = "study:welcome";

export function useAuthSubmit(mode: "login" | "signup") {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      apiFetch<Omit<Me, "auth_mode">>(`/auth/${mode}`, { method: "POST", body: JSON.stringify(body) }),
    onSuccess: (user) => {
      sessionStorage.setItem(WELCOME_KEY, "1");
      qc.setQueryData<Me>(ME_KEY, { ...user, auth_mode: "password" });
    },
  });
}

export function useSignOut() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  return useMutation({
    mutationFn: () => apiFetch<void>("/auth/logout", { method: "POST" }),
    onSettled: () => {
      qc.clear();
      qc.setQueryData(ME_KEY, null);
      navigate("/login");
    },
  });
}

const MESSAGES: Record<string, string> = {
  bad_credentials: "Wrong email or password.",
  email_taken: "That email already has an account. Log in instead.",
  too_many_attempts: "Too many attempts. Wait a few minutes and try again.",
};

export function authMessage(error: unknown): string | null {
  if (error instanceof ApiError) {
    return MESSAGES[error.code] ?? Object.values(error.fields ?? {})[0] ?? fieldMessage(error);
  }
  return fieldMessage(error);
}

/** Only same-site paths: "/x" yes, "//evil" and "/\evil" no. */
export function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/\\") ? next : "/";
}

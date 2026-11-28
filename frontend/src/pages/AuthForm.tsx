import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { Button } from "../components/ui/Button";
import { authMessage, useAuthSubmit } from "../services/auth";

const inputClass = "field w-full";

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const signup = mode === "signup";
  const [params] = useSearchParams();
  const submit = useAuthSubmit(mode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const message = submit.error ? authMessage(submit.error) : null;
  const search = params.get("next") ? `?next=${encodeURIComponent(params.get("next")!)}` : "";

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    submit.mutate({ email, password });
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-sm flex-col justify-center px-5 py-10">
      <p className="text-[0.95rem] font-semibold tracking-tight">study</p>
      <h1 className="mt-10 text-2xl font-semibold tracking-tight">{signup ? "Create an account" : "Log in"}</h1>
      <p className="mt-1 mb-8 text-sm text-ink-muted">
        {signup ? "Turn your lecture slides into flashcards and quizzes." : "Welcome back. Pick up where you left off."}
      </p>
      <form onSubmit={onSubmit} className="flex flex-col gap-4">
        <div>
          <label htmlFor="email" className="mb-1.5 block text-sm font-medium">Email</label>
          <input id="email" type="email" required autoComplete="email" value={email}
            onChange={(e) => setEmail(e.target.value)} className={inputClass} />
        </div>
        <div>
          <label htmlFor="password" className="mb-1.5 block text-sm font-medium">Password</label>
          <input id="password" type="password" required autoComplete={signup ? "new-password" : "current-password"}
            value={password} onChange={(e) => setPassword(e.target.value)} className={inputClass} />
        </div>
        {message ? <p role="alert" className="text-sm text-danger">{message}</p> : null}
        <Button type="submit" variant="primary" disabled={submit.isPending} className="mt-2 min-h-9">
          {signup ? "Sign up" : "Log in"}
        </Button>
      </form>
      <p className="mt-6 text-sm text-ink-muted">
        {signup ? "Already have an account? " : "No account yet? "}
        <Link to={`${signup ? "/login" : "/signup"}${search}`} className="link">
          {signup ? "Log in" : "Sign up"}
        </Link>
      </p>
    </main>
  );
}

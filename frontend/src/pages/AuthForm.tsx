import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { Button } from "../components/ui/Button";
import { authMessage, useAuthSubmit } from "../services/auth";

const inputClass = "w-full rounded-sm border border-line bg-paper px-2.5 py-1.5 text-sm";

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
    <main className="mx-auto flex min-h-screen max-w-sm flex-col justify-center px-4 py-10">
      <p className="font-serif text-lg font-semibold tracking-tight">study</p>
      <h1 className="mt-4 mb-6 border-b border-line pb-3 font-serif text-2xl font-semibold tracking-tight">
        {signup ? "Create an account" : "Log in"}
      </h1>
      <form onSubmit={onSubmit} className="flex flex-col gap-4">
        <div>
          <label htmlFor="email" className="mb-1 block text-sm font-medium">Email</label>
          <input id="email" type="email" required autoComplete="email" value={email}
            onChange={(e) => setEmail(e.target.value)} className={inputClass} />
        </div>
        <div>
          <label htmlFor="password" className="mb-1 block text-sm font-medium">Password</label>
          <input id="password" type="password" required autoComplete={signup ? "new-password" : "current-password"}
            value={password} onChange={(e) => setPassword(e.target.value)} className={inputClass} />
        </div>
        {message ? <p role="alert" className="text-sm text-danger">{message}</p> : null}
        <Button type="submit" variant="primary" disabled={submit.isPending}>
          {signup ? "Sign up" : "Log in"}
        </Button>
      </form>
      <p className="mt-6 text-sm text-ink-muted">
        {signup ? "Already have an account? " : "No account yet? "}
        <Link to={`${signup ? "/login" : "/signup"}${search}`} className="text-accent underline">
          {signup ? "Log in" : "Sign up"}
        </Link>
      </p>
    </main>
  );
}

import { useEffect, useRef, useState } from "react";
import { WELCOME_KEY, useSignOut } from "../../services/auth";
import { Button } from "../ui/Button";

/** Shown right after you log in or sign up, until you say yes. No logs you out and leaves. */
export function WelcomeNotice() {
  const [open, setOpen] = useState(() => sessionStorage.getItem(WELCOME_KEY) === "1");
  const yes = useRef<HTMLButtonElement>(null);
  const signOut = useSignOut();

  useEffect(() => {
    if (open) yes.current?.focus();
  }, [open]);

  function accept() {
    sessionStorage.removeItem(WELCOME_KEY);
    setOpen(false);
  }

  function refuse() {
    sessionStorage.removeItem(WELCOME_KEY);
    // browsers won't let a page close its own tab, so log out and blank the page instead
    signOut.mutate(undefined, { onSettled: () => window.location.replace("about:blank") });
  }

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 px-4 backdrop-blur-[2px]">
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Heads up"
        aria-describedby="welcome-text"
        className="w-full max-w-sm rounded-xl border border-line bg-surface p-6 shadow-2xl shadow-black/30"
      >
        <p id="welcome-text" className="text-sm leading-relaxed">
          dont burn through my credits so be mindful and all the slides you put in this i will be
          looking through so dont blame me
        </p>
        <div className="mt-5 flex gap-2">
          <Button ref={yes} variant="primary" className="flex-1" onClick={accept}>
            Yes
          </Button>
          <Button className="flex-1" onClick={refuse} disabled={signOut.isPending}>
            No
          </Button>
        </div>
      </div>
    </div>
  );
}

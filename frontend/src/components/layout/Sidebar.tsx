import { useState } from "react";
import { NavLink } from "react-router";
import { useMe, useSignOut } from "../../services/auth";
import { useDashboard } from "../../services/study";

const workspace: { to: string; label: string }[] = [
  { to: "/", label: "Dashboard" },
  { to: "/library", label: "Library" },
  { to: "/study", label: "Study" },
  { to: "/quiz", label: "Quiz" },
  { to: "/assistant", label: "Assistant" },
];
const account: { to: string; label: string }[] = [
  { to: "/usage", label: "Usage" },
  { to: "/settings", label: "Settings" },
];

const row = "flex h-8 items-center gap-2 rounded-sm px-2.5 text-sm transition-colors duration-150";
const navClass = ({ isActive }: { isActive: boolean }) =>
  `${row} ${isActive ? "bg-ink/[0.07] font-medium text-ink" : "text-ink-muted hover:bg-ink/[0.04] hover:text-ink"}`;

/** Cards waiting today, shown next to Study. Hidden until the dashboard has loaded. */
function DueCount() {
  const d = useDashboard().data;
  const n = d && typeof d.due_count === "number" ? d.due_count + d.new_count : 0;
  if (n <= 0) return null;
  return (
    <span className="ml-auto text-xs font-normal text-ink-faint tabular-nums">
      {n}
      <span className="sr-only"> cards to study</span>
    </span>
  );
}

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const me = useMe().data;
  const signOut = useSignOut();
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));
  function toggleTheme() {
    document.documentElement.classList.toggle("dark", !dark);
    localStorage.setItem("study:theme", dark ? "light" : "dark");
    setDark(!dark);
  }

  return (
    <>
      <nav aria-label="Main">
        <ul className="flex flex-col gap-px">
          {workspace.map(({ to, label }) => (
            <li key={to}>
              <NavLink to={to} end={to === "/"} onClick={onNavigate} className={navClass}>
                {label}
                {to === "/study" ? <DueCount /> : null}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>

      <div className="mt-6 md:mt-auto">
        <ul className="flex flex-col gap-px">
          {account.map(({ to, label }) => (
            <li key={to}>
              <NavLink to={to} onClick={onNavigate} className={navClass}>
                {label}
              </NavLink>
            </li>
          ))}
          <li>
            <button
              type="button"
              aria-pressed={dark}
              onClick={toggleTheme}
              className={`${row} w-full text-ink-muted hover:bg-ink/[0.04] hover:text-ink`}
            >
              Dark mode
              <span
                aria-hidden
                className={`ml-auto flex h-4 w-7 items-center rounded-full p-0.5 transition-colors duration-150 ${dark ? "bg-ink" : "bg-line-strong"}`}
              >
                <span
                  className={`size-3 rounded-full bg-paper transition-transform duration-150 ${dark ? "translate-x-3" : ""}`}
                />
              </span>
            </button>
          </li>
        </ul>

        {me?.auth_mode === "password" ? (
          <div className="mt-3 flex items-center gap-2.5 border-t border-line px-2.5 pt-3">
            <span
              aria-hidden
              className="flex size-7 shrink-0 items-center justify-center rounded-full border border-line bg-surface text-xs font-medium text-ink-muted uppercase"
            >
              {me.email?.[0] ?? "?"}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs text-ink" title={me.email ?? undefined}>
                {me.email}
              </p>
              <button
                type="button"
                onClick={() => signOut.mutate()}
                className="text-xs text-ink-muted transition-colors hover:text-ink"
              >
                Sign out
              </button>
            </div>
          </div>
        ) : null}
      </div>
    </>
  );
}

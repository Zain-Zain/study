import { NavLink } from "react-router";
import { useMe, useSignOut } from "../../services/auth";
import { Button } from "../ui/Button";

const items: { to: string; label: string }[] = [
  { to: "/", label: "Dashboard" },
  { to: "/library", label: "Library" },
  { to: "/study", label: "Study" },
  { to: "/quiz", label: "Quiz" },
  { to: "/assistant", label: "Assistant" },
  { to: "/usage", label: "Usage" },
  { to: "/settings", label: "Settings" },
];

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const me = useMe().data;
  const signOut = useSignOut();
  return (
    <>
    <nav aria-label="Main">
      <ul className="flex flex-col gap-0.5">
        {items.map(({ to, label }) => (
          <li key={to}>
            <NavLink
              to={to}
              end={to === "/"}
              onClick={onNavigate}
              className={({ isActive }) =>
                `flex items-center rounded-sm px-2.5 py-1.5 text-sm transition-colors ${
                  isActive
                    ? "bg-paper font-medium text-accent ring-1 ring-line"
                    : "text-ink-muted hover:bg-paper hover:text-ink"
                }`
              }
            >
              {label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
    {me?.auth_mode === "password" ? (
      <div className="mt-6 border-t border-line px-2.5 pt-3">
        <p className="truncate text-xs text-ink-muted">{me.email}</p>
        <Button variant="ghost" className="mt-1 -ml-3" onClick={() => signOut.mutate()}>
          Sign out
        </Button>
      </div>
    ) : null}
    </>
  );
}

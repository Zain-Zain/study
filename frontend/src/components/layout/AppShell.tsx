import { Menu, X } from "lucide-react";
import { useState } from "react";
import { Link, Outlet } from "react-router";
import { Sidebar } from "./Sidebar";
import { WelcomeNotice } from "./WelcomeNotice";

function Wordmark() {
  return (
    <Link to="/" className="rounded-sm text-[0.95rem] font-semibold tracking-tight">
      study
    </Link>
  );
}

export function AppShell() {
  const [open, setOpen] = useState(false);
  return (
    <div className="min-h-screen md:grid md:grid-cols-[15rem_1fr]">
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-line bg-sidebar/90 px-4 py-2.5 backdrop-blur md:hidden">
        <Wordmark />
        <button
          type="button"
          aria-expanded={open}
          aria-controls="mobile-nav"
          aria-label={open ? "Close menu" : "Open menu"}
          onClick={() => setOpen((v) => !v)}
          className="inline-flex size-8 items-center justify-center rounded-sm text-ink-muted transition-colors hover:bg-hover hover:text-ink"
        >
          {open ? <X aria-hidden className="size-4" /> : <Menu aria-hidden className="size-4" />}
        </button>
      </header>
      {open ? (
        <div id="mobile-nav" className="border-b border-line bg-sidebar px-3 py-3 md:hidden">
          <Sidebar onNavigate={() => setOpen(false)} />
        </div>
      ) : null}
      <aside className="hidden border-r border-line bg-sidebar px-3 pt-4 pb-3 md:sticky md:top-0 md:flex md:h-screen md:flex-col md:overflow-y-auto">
        <div className="mb-5 px-2.5 py-1">
          <Wordmark />
        </div>
        <Sidebar />
      </aside>
      <main className="min-w-0 px-5 pt-8 pb-16 md:px-10 md:pt-12 lg:px-14">
        <div className="mx-auto max-w-5xl">
          <Outlet />
        </div>
      </main>
      <WelcomeNotice />
    </div>
  );
}

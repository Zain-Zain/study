import { Menu, X } from "lucide-react";
import { useState } from "react";
import { Outlet } from "react-router";
import { Sidebar } from "./Sidebar";
import { WelcomeNotice } from "./WelcomeNotice";

function Wordmark() {
  return <span className="font-serif text-lg font-semibold tracking-tight">study</span>;
}

export function AppShell() {
  const [open, setOpen] = useState(false);
  return (
    <div className="min-h-screen md:grid md:grid-cols-[14rem_1fr]">
      <header className="flex items-center justify-between border-b border-line bg-paper-2 px-4 py-2 md:hidden">
        <Wordmark />
        <button
          type="button"
          aria-expanded={open}
          aria-controls="mobile-nav"
          aria-label={open ? "Close menu" : "Open menu"}
          onClick={() => setOpen((v) => !v)}
          className="inline-flex size-9 items-center justify-center rounded-sm border border-line bg-paper transition-colors hover:bg-paper-2"
        >
          {open ? <X aria-hidden className="size-4" /> : <Menu aria-hidden className="size-4" />}
        </button>
      </header>
      {open ? (
        <div id="mobile-nav" className="border-b border-line bg-paper-2 px-3 py-3 md:hidden">
          <Sidebar onNavigate={() => setOpen(false)} />
        </div>
      ) : null}
      <aside className="hidden border-r border-line bg-paper-2 px-3 py-5 md:sticky md:top-0 md:flex md:h-screen md:flex-col md:overflow-y-auto">
        <div className="mb-6 px-2.5">
          <Wordmark />
        </div>
        <Sidebar />
      </aside>
      <main className="min-w-0 px-4 py-6 md:px-10 md:py-9">
        <div className="mx-auto max-w-3xl">
          <Outlet />
        </div>
      </main>
      <WelcomeNotice />
    </div>
  );
}

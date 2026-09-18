"use client";

import { Bell, User } from "lucide-react";

export function Header({ title, hide, actions }: { title: string; hide?: boolean; actions?: React.ReactNode }) {
  if (hide) {
    return (
      <header className="h-16 border-b border-flow-border/70 bg-flow-surface/80 backdrop-blur-md" />
    );
  }

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-flow-border/70 bg-flow-surface/80 px-6 backdrop-blur-md">
      <div className="flex items-center gap-3">
        <h1 className="text-lg font-semibold tracking-tight text-flow-text">{title}</h1>
      </div>
      <div className="flex items-center gap-3">
        {actions}
        <button className="relative inline-flex items-center justify-center rounded-xl border border-flow-border bg-flow-surface/90 p-2.5 text-flow-text-dim transition hover:border-flow-navy-3/60 hover:text-flow-text">
          <Bell className="h-5 w-5" />
          <span className="absolute -right-0.5 -top-0.5 h-2 w-2 rounded-full border-2 border-flow-surface bg-flow-red" />
        </button>
        <button className="inline-flex items-center gap-2 rounded-xl border border-flow-border bg-flow-surface/90 px-3 py-2 text-sm text-flow-text-dim transition hover:border-flow-navy-3/60 hover:text-flow-text">
          <User className="h-4 w-4" />
          <span className="hidden sm:inline">Account</span>
        </button>
      </div>
    </header>
  );
}

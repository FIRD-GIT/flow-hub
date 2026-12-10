"use client";

import Link from "next/link";
import { HeartPulse, User } from "lucide-react";

export function Header({ title, hide, actions }: { title: string; hide?: boolean; actions?: React.ReactNode }) {
  if (hide) {
    return (
      <header className="h-16 border-b border-flow-border/70 bg-flow-surface/80 backdrop-blur-md" />
    );
  }

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-flow-border/70 bg-flow-surface/80 pl-16 pr-4 backdrop-blur-md md:px-6">
      <div className="min-w-0 flex items-center gap-3">
        <h1 className="truncate text-lg font-semibold tracking-tight text-flow-text">{title}</h1>
      </div>
      <div className="flex shrink-0 items-center gap-2 sm:gap-3">
        {actions}
        <Link
          href="/health"
          aria-label="Health checks"
          title="Health checks"
          className="focus-visible-ring inline-flex items-center justify-center rounded-xl border border-flow-border bg-flow-surface/90 p-2.5 text-flow-text-dim transition-colors hover:border-flow-navy-3/60 hover:text-flow-text"
        >
          <HeartPulse className="h-5 w-5" aria-hidden="true" />
        </Link>
        <Link
          href="/settings"
          aria-label="Settings"
          className="focus-visible-ring inline-flex items-center gap-2 rounded-xl border border-flow-border bg-flow-surface/90 px-3 py-2 text-sm text-flow-text-dim transition-colors hover:border-flow-navy-3/60 hover:text-flow-text"
        >
          <User className="h-4 w-4" />
          <span className="hidden sm:inline">Settings</span>
        </Link>
      </div>
    </header>
  );
}

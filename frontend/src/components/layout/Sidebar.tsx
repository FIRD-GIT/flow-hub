"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  Briefcase,
  Clapperboard,
  HeartPulse,
  LayoutDashboard,
  Menu,
  MessageSquare,
  Settings,
  Sparkles,
  TrendingUp,
  X,
  Zap,
} from "lucide-react";
import { useState } from "react";

const navItems = [
  { href: "/", icon: LayoutDashboard, label: "Dashboard", section: "OVERVIEW" },
  { href: "/jobs", icon: Briefcase, label: "Applications", section: "OVERVIEW" },
  { href: "/trading", icon: Zap, label: "Trading", section: "OVERVIEW" },
  { href: "/finance", icon: TrendingUp, label: "Portfolio", section: "OVERVIEW" },
  { href: "/flow", icon: MessageSquare, label: "Chief of Staff", section: "OVERVIEW" },
  { href: "/clipping", icon: Clapperboard, label: "Clipping", section: "OVERVIEW" },
  { href: "/flow-command-centre", icon: LayoutDashboard, label: "FLO Command Centre", section: "COMMAND" },
  { href: "/health", icon: HeartPulse, label: "Health", section: "SYSTEM" },
  { href: "/agents", icon: Activity, label: "Agents", section: "SYSTEM" },
  { href: "/settings", icon: Settings, label: "Settings", section: "SYSTEM" },
];

export function Sidebar() {
  const [isMobileOpen, setIsMobileOpen] = useState(false);
  const pathname = usePathname();

  const closeMobile = () => setIsMobileOpen(false);

  return (
    <>
      {/* Mobile overlay */}
      {isMobileOpen && (
        <button
          type="button"
          aria-label="Close navigation"
          className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm md:hidden"
          onClick={closeMobile}
        />
      )}

      {/* Mobile menu button */}
      <button
        onClick={() => setIsMobileOpen(!isMobileOpen)}
        className="md:hidden fixed top-4 left-4 z-50 min-w-[44px] min-h-[44px] p-2 rounded-lg bg-flow-surface/80 backdrop-blur-xs border border-flow-border/60 text-flow-text active:scale-95 transition-transform flex items-center justify-center"
        aria-label="Toggle menu"
      >
        {isMobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
      </button>

      {/* Sidebar */}
      <aside
        className={`
          fixed md:static top-0 left-0 z-40
          w-64 bg-flow-surface/80 backdrop-blur-xs border-r border-flow-border/60
          min-h-screen p-4
          transition-transform duration-300 ease-out
          ${isMobileOpen ? "translate-x-0" : "-translate-x-full md:translate-x-0"}
        `}
      >
        <div className="mb-8 flex items-center gap-2">
          <div className="w-10 h-10 rounded-lg bg-gradient-navy flex items-center justify-center shadow-navy-glow">
            <Sparkles className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-flow-text tracking-tight">FLOW Hub</h1>
            <p className="text-[10px] text-flow-muted uppercase tracking-wider">Chief of Staff</p>
          </div>
        </div>

        <nav className="space-y-6">
          {["OVERVIEW", "COMMAND", "SYSTEM"].map((sectionName) => (
            <div key={sectionName}>
              <p className="px-3 mb-2 text-[10px] font-semibold tracking-[0.15em] text-flow-text-dim uppercase">
                {sectionName}
              </p>
              <div className="space-y-1">
                {navItems
                  .filter((item) => item.section === sectionName)
                  .map((item) => {
                    const isActive = pathname === item.href;
                    const Icon = item.icon;
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        onClick={closeMobile}
                        aria-current={isActive ? "page" : undefined}
                        className={`flex items-center gap-3 px-3 py-2 rounded-xl text-sm font-medium transition-colors duration-200 focus-visible-ring ${
                          isActive
                            ? "bg-blue-500/10 text-blue-400 border border-blue-500/20"
                            : "text-flow-muted hover:text-flow-text hover:bg-flow-surface-2/60 border border-transparent"
                        }`}
                      >
                        <Icon className="w-4 h-4 flex-shrink-0" />
                        <span>{item.label}</span>
                      </Link>
                    );
                  })}
              </div>
            </div>
          ))}
        </nav>

        <div className="absolute bottom-4 left-4 right-4">
          <div className="glass rounded-lg p-3">
            <p className="text-xs text-flow-text-dim">Service status varies</p>
            <Link
              href="/health"
              onClick={closeMobile}
              className="mt-1 inline-block text-[10px] text-flow-navy-4 hover:underline focus-visible-ring"
            >
              Open health checks
            </Link>
          </div>
        </div>
      </aside>
    </>
  );
}

"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  Briefcase,
  HeartPulse,
  LayoutDashboard,
  Mail,
  Menu,
  MessageSquare,
  Search,
  Settings,
  Sparkles,
  TrendingUp,
  X,
  Zap,
} from "lucide-react";
import { useState } from "react";

const navItems = [
  { href: "/", icon: LayoutDashboard, label: "Dashboard", section: "Overview" },
  { href: "/jobs", icon: Briefcase, label: "Job Tracker", section: "Overview" },
  { href: "/discovery", icon: Search, label: "Discovery", section: "Overview" },
  { href: "/trading", icon: TrendingUp, label: "Trading", section: "Overview" },
  { href: "/emails", icon: Mail, label: "Email Updates", section: "Workspace" },
  { href: "/flow", icon: MessageSquare, label: "Chief of Staff", section: "Workspace" },
  { href: "/health", icon: HeartPulse, label: "Health", section: "Workspace" },
  { href: "/agents", icon: Activity, label: "Agents", section: "Workspace" },
  { href: "/settings", icon: Settings, label: "Settings", section: "System" },
];

export function Sidebar() {
  const [isMobileOpen, setIsMobileOpen] = useState(false);
  const pathname = usePathname();

  const closeMobile = () => setIsMobileOpen(false);

  return (
    <>
      {/* Mobile overlay */}
      {isMobileOpen && (
        <div
          className="fixed inset-0 bg-black/60 backdrop-blur-sm z-40 lg:hidden"
          onClick={closeMobile}
        />
      )}

      {/* Mobile menu button */}
      <button
        onClick={() => setIsMobileOpen(!isMobileOpen)}
        className="lg:hidden fixed top-4 left-4 z-50 p-2 rounded-lg bg-flow-surface/80 backdrop-blur-xs border border-flow-border/60 text-flow-text"
        aria-label="Toggle menu"
      >
        {isMobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
      </button>

      {/* Sidebar */}
      <aside
        className={`
          fixed lg:static top-0 left-0 z-40
          w-64 bg-flow-surface/80 backdrop-blur-xs border-r border-flow-border/60
          min-h-screen p-4
          transition-transform duration-300 ease-out
          ${isMobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}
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

        <nav className="space-y-1">
          {navItems.map((item) => {
            const isActive = pathname === item.href;
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={closeMobile}
                className={`
                  flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium
                  transition-all duration-200
                  ${
                    isActive
                      ? "bg-flow-navy/20 text-flow-navy-4 border border-flow-navy-4/30 shadow-navy-glow-sm"
                      : "text-flow-muted hover:text-flow-text hover:bg-flow-surface-2 hover:border-flow-border/40 border border-transparent"
                  }
                `}
              >
                <Icon className="w-5 h-5 flex-shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="absolute bottom-4 left-4 right-4">
          <div className="glass rounded-lg p-3">
            <div className="flex items-center gap-2">
              <div className="w-2 h-2 rounded-full bg-flow-green animate-pulse-glow" />
              <span className="text-xs text-flow-text-dim">System Online</span>
            </div>
            <p className="text-[10px] text-flow-muted mt-1">All agents active</p>
          </div>
        </div>
      </aside>
    </>
  );
}

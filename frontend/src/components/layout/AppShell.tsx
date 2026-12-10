"use client";

import { createContext, useContext, useEffect, useState } from "react";
import { Sidebar } from "./Sidebar";
import { Header } from "./Header";

type Meta = {
  title: string;
  description?: string;
  actions?: React.ReactNode;
  hideHeader?: boolean;
};

const Ctx = createContext<{ meta: Meta; setMeta: (m: Meta) => void }>({
  meta: { title: "FLOW Hub" },
  setMeta: () => {},
});

export function usePageMeta(meta: Meta) {
  const { setMeta } = useContext(Ctx);
  useEffect(() => {
    setMeta(meta);
  }, [meta.title, meta.description, meta.hideHeader, setMeta]);
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const [meta, setMeta] = useState<Meta>({ title: "FLOW Hub" });

  useEffect(() => {
    const pathMap: Record<string, string> = {
      "/": "Dashboard",
      "/jobs": "Job Tracker",
      "/jobs/[id]": "Job Detail",
      "/discovery": "Discovery Inbox",
      "/trading": "Trading",
      "/finance": "Paper Portfolio",
      "/emails": "Email Updates",
      "/email-updates": "Email Updates",
      "/flow": "Chief of Staff",
      "/flow-command-centre": "FLO Command Centre",
      "/health": "Health Checks",
      "/agents": "Agent Dashboard",
      "/settings": "Settings",
    };
    const title = pathMap[window.location.pathname] || "FLOW Hub";
    setMeta({ title });
  }, [setMeta]);

  return (
    <Ctx.Provider value={{ meta, setMeta }}>
      <div className="flex min-h-screen bg-flow-bg text-flow-text">
        <Sidebar />
        <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
          <Header title={meta.title} hide={!!meta.hideHeader} actions={meta.actions} />
          <main className="flex-1 overflow-auto bg-flow-bg">
            <div className="mx-auto w-full max-w-7xl px-6 py-6">{children}</div>
          </main>
        </div>
      </div>
    </Ctx.Provider>
  );
}
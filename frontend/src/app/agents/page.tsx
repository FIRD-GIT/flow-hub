import { Activity } from "lucide-react";

export default function AgentsPage() {
  return (
    <div className="min-h-screen">
      <header className="mb-8">
        <div className="flex items-center gap-3">
          <Activity className="w-8 h-8 text-flow-navy-4" />
          <h1 className="text-display-lg text-flow-text">Agent Dashboard</h1>
        </div>
        <p className="text-body-md text-flow-muted mt-2">
          Multi-agent workforce management
        </p>
      </header>

      <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6">
        <h2 className="text-lg font-semibold mb-4">Agent Hierarchy</h2>
        <p className="text-flow-muted">Loading agents...</p>
      </div>
    </div>
  );
}
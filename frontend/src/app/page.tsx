"use client";

import { Activity, Briefcase, TrendingUp, HeartPulse } from "lucide-react";
import { useEffect, useState } from "react";
import Link from "next/link";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function Dashboard() {
  const [followUps, setFollowUps] = useState<{ total_count: number; items: { id: number; company: string; role: string }[] }>({ total_count: 0, items: [] });
  useEffect(() => { fetch(`${API_BASE}/api/jobs/follow-ups`).then((response) => response.ok ? response.json() : Promise.reject()).then(setFollowUps).catch(() => setFollowUps({ total_count: 0, items: [] })); }, []);
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6">
          <div className="flex items-center gap-3 mb-4">
            <Briefcase className="w-6 h-6 text-flow-navy-4" />
            <h2 className="text-lg font-semibold text-flow-text">Job Tracker</h2>
          </div>
          <p className="text-flow-muted">Track graduate job applications</p>
          <div className="mt-4 text-2xl font-bold text-flow-text">0</div>
        </div>

        <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6">
          <div className="flex items-center gap-3 mb-4">
            <TrendingUp className="w-6 h-6 text-flow-green" />
            <h2 className="text-lg font-semibold text-flow-text">Trading</h2>
          </div>
          <p className="text-flow-muted">SMC signals & Analysis</p>
          <div className="mt-4 text-2xl font-bold text-flow-text">0</div>
        </div>

        <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6">
          <div className="flex items-center gap-3 mb-4">
            <HeartPulse className="w-6 h-6 text-flow-red" />
            <h2 className="text-lg font-semibold text-flow-text">Health</h2>
          </div>
          <p className="text-flow-muted">Service monitoring</p>
          <div className="mt-4 text-2xl font-bold text-flow-green">All OK</div>
        </div>

        <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6">
          <div className="flex items-center gap-3 mb-4">
            <Activity className="w-6 h-6 text-flow-navy-4" />
            <h2 className="text-lg font-semibold text-flow-text">Agents</h2>
          </div>
          <p className="text-flow-muted">Multi-agent workforce</p>
          <div className="mt-4 text-2xl font-bold text-flow-text">0</div>
        </div>
      </div>
      <div className="mt-6 bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6">
        <div className="flex items-start justify-between gap-4"><div><div className="flex items-center gap-3"><Briefcase className="w-6 h-6 text-flow-navy-4" /><h2 className="text-lg font-semibold text-flow-text">Applications needing attention</h2></div><p className="text-flow-muted mt-2">{followUps.total_count} follow-up{followUps.total_count === 1 ? "" : "s"} in the read-only queue</p></div><Link href="/jobs" className="text-flow-navy-4 text-sm hover:underline">Open Job Tracker</Link></div>
        {followUps.items.length > 0 && <ul className="mt-4 space-y-2 text-sm">{followUps.items.slice(0, 3).map((item) => <li key={item.id} className="border-t border-flow-border/60 pt-2 first:border-t-0 first:pt-0"><span className="font-medium">{item.company}</span><span className="text-flow-muted"> · {item.role}</span></li>)}</ul>}
      </div>
    </div>
  );
}
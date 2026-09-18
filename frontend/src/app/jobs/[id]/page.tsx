"use client";

import { ArrowLeft, Briefcase, ExternalLink, Pencil } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Job, JobActivity } from "@/types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const statusVariant: Record<Job["status"], "green" | "yellow" | "red" | "blue" | "gray"> = {
  saved: "gray", applied: "blue", assessment: "yellow", interview: "yellow", offer: "green", rejected: "red", withdrawn: "gray",
};

export default function JobDetailPage({ params }: { params: { id: string } }) {
  const [job, setJob] = useState<Job | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activities, setActivities] = useState<JobActivity[]>([]);
  useEffect(() => {
    const id = Number(params.id);
    if (!Number.isInteger(id) || id < 1) { setError("This application ID is not valid."); setLoading(false); return; }
    Promise.all([
      fetch(`${API_BASE}/api/jobs/${id}`),
      fetch(`${API_BASE}/api/jobs/${id}/activity`),
    ]).then(async ([jobResponse, activityResponse]) => {
      if (jobResponse.status === 404) throw new Error("Application not found.");
      if (!jobResponse.ok) throw new Error("Could not load this application.");
      const jobData = await jobResponse.json();
      const activityData = activityResponse.ok ? await activityResponse.json() : [];
      setJob(jobData);
      setActivities(activityData);
    }).catch((reason) => setError(reason instanceof Error ? reason.message : "Could not load this application.")).finally(() => setLoading(false));
  }, [params.id]);
  if (loading) return <State title="Loading application…" />;
  if (error || !job) return <State title="Application unavailable" message={error || "This application may have been deleted."} />;
  const jobUrl = job.job_url || job.url;
  const milestones = [{ label: "Added / tracked", date: job.created_at }, ...(job.date_applied ? [{ label: "Application date", date: job.date_applied }] : []), ...(job.deadline ? [{ label: "Deadline", date: job.deadline }] : []), ...(job.next_action_at ? [{ label: "Next action", date: job.next_action_at }] : []), { label: `Current status: ${labelStatus(job.status)}`, date: job.updated_at }];
  return <main className="min-h-screen p-6"><div className="max-w-4xl mx-auto"><Link href="/jobs" className="inline-flex items-center gap-2 text-flow-navy-4 text-sm hover:underline"><ArrowLeft className="w-4 h-4" />Back to applications</Link><header className="mt-6 flex items-start justify-between gap-4 flex-wrap"><div className="flex items-start gap-3"><Briefcase className="w-8 h-8 text-flow-navy-4 mt-1" /><div><h1 className="text-3xl font-bold">{job.role}</h1><p className="text-flow-muted text-lg mt-1">{job.company}</p></div></div><div className="flex items-center gap-3"><Badge variant={statusVariant[job.status]}>{labelStatus(job.status)}</Badge><Link href={`/jobs?edit=${job.id}`}><Button variant="secondary"><Pencil className="w-4 h-4 mr-2 inline" />Edit application</Button></Link></div></header><div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-8"><Info label="Source" value={job.source} /><Info label="Location" value={job.location} /><Info label="Salary" value={job.salary} /><Info label="Date applied" value={formatDate(job.date_applied)} /><Info label="Deadline" value={formatDate(job.deadline)} /><Info label="Next action" value={formatDate(job.next_action_at)} /></div>{jobUrl && <a href={jobUrl} target="_blank" rel="noreferrer" className="mt-6 inline-flex items-center gap-2 text-flow-navy-4 hover:underline"><ExternalLink className="w-4 h-4" />Open job posting</a>}<section className="mt-8 bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-lg p-6"><h2 className="text-xl font-semibold">Notes</h2><p className="mt-3 whitespace-pre-wrap text-flow-muted">{job.notes || "No notes recorded."}</p></section><section className="mt-6 bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6"><h2 className="text-xl font-semibold">Important dates</h2><p className="text-flow-muted text-xs mt-1">Derived from application fields; this is not a complete historical activity log.</p><ol className="mt-5 space-y-4">{milestones.map((milestone) => <li key={`${milestone.label}-${milestone.date}`} className="flex items-start gap-3"><span className="mt-1.5 h-2 w-2 rounded-full bg-flow-navy shrink-0" /><div><p className="font-medium">{milestone.label}</p><p className="text-flow-muted text-sm">{formatDate(milestone.date)}</p></div></li>)}</ol></section><section className="mt-6 bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6"><h2 className="text-xl font-semibold">Activity history</h2><p className="text-flow-muted text-xs mt-1">Internal application changes recorded by FLOW Hub.</p>{activities.length === 0 ? <p className="text-flow-muted text-sm mt-5">No activity history recorded yet.</p> : <ol className="mt-5 space-y-4">{activities.map((activity) => <li key={activity.id} className="flex items-start gap-3"><span className="mt-1.5 h-2 w-2 rounded-full bg-flow-navy shrink-0" /><div><div className="flex items-center gap-2"><p className="font-medium">{activity.details}</p><Badge variant={activity.action === "status_changed" ? "blue" : "gray"}>{activity.action.replaceAll("_", " ")}</Badge></div><p className="text-flow-muted text-sm">{formatDate(activity.timestamp)}</p></div></li>)}</ol>}</section></div></main>;
}

function State({ title, message }: { title: string; message?: string }) { return <main className="min-h-screen p-6"><div className="max-w-4xl mx-auto"><Link href="/jobs" className="inline-flex items-center gap-2 text-flow-navy-4 text-sm hover:underline"><ArrowLeft className="w-4 h-4" />Back to applications</Link><div className="mt-8 bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-8"><h1 className="text-2xl font-semibold">{title}</h1><p className="text-flow-muted mt-2">{message || "Please wait while the application loads."}</p></div></div></main>; }
function labelStatus(status: string) { return status.charAt(0).toUpperCase() + status.slice(1); }
function formatDate(value?: string | null) { if (!value) return "—"; const date = new Date(value); return Number.isNaN(date.getTime()) ? value : date.toLocaleString([], { dateStyle: "medium", timeStyle: "short" }); }
function Info({ label, value }: { label: string; value?: string | null }) { return <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-4"><p className="text-flow-muted text-xs uppercase tracking-wide">{label}</p><p className="mt-2">{value || "—"}</p></div>; }
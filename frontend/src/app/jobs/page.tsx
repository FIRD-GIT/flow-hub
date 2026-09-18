"use client";

import { Briefcase, Check, Eye, Pencil, Plus, RefreshCw, Search, Trash2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { useJobs } from "@/hooks/useJobs";
import { Job } from "@/types";
import Link from "next/link";
import { usePageMeta } from "@/components/layout/AppShell";

const STATUSES = ["saved", "applied", "assessment", "interview", "offer", "rejected", "withdrawn"] as const;
const statusVariant: Record<Job["status"], "green" | "yellow" | "red" | "blue" | "gray"> = {
  saved: "gray", applied: "blue", assessment: "yellow", interview: "yellow",
  offer: "green", rejected: "red", withdrawn: "gray",
};

export default function JobsPage() {
  const { jobs, followUps, summary, loading, error, addJob, updateJob, deleteJob, refetch, scanEmails, scanLoading, scanResult } = useJobs();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [modal, setModal] = useState<"add" | "edit" | null>(null);
  const [selected, setSelected] = useState<Job | null>(null);
  const [sort, setSort] = useState("newest");
  useEffect(() => {
    const editId = new URLSearchParams(window.location.search).get("edit");
    const job = jobs.find((item) => item.id === Number(editId));
    if (job) { setSelected(job); setModal("edit"); }
  }, [jobs]);
  const filteredJobs = useMemo(() => jobs.filter((job) => {
    const query = search.toLowerCase();
    return (status === "all" || job.status === status) && (!query || `${job.company} ${job.role}`.toLowerCase().includes(query));
  }).sort((a, b) => {
    if (sort === "company") return a.company.localeCompare(b.company);
    if (sort === "oldest") return new Date(a.created_at).getTime() - new Date(b.created_at).getTime();
    if (sort === "deadline") return dateSort(a.deadline, b.deadline);
    if (sort === "next_action") return dateSort(a.next_action_at, b.next_action_at);
    return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
  }), [jobs, search, status, sort]);
  const active = jobs.filter((job) => ["applied", "assessment", "interview", "offer"].includes(job.status)).length;
  const count = (value: string) => jobs.filter((job) => job.status === value).length;
  const closeModal = () => { setModal(null); setSelected(null); };
  const submit = async (data: Record<string, unknown>) => { if (modal === "edit" && selected) await updateJob(selected.id, data); else await addJob(data); closeModal(); };
  const remove = async (job: Job) => { if (window.confirm(`Delete the ${job.role} application at ${job.company}?`)) await deleteJob(job.id); };

  usePageMeta({
    title: "Job Tracker",
    actions: (
      <>
        <Button onClick={() => setModal("add")}>
          <Plus className="w-4 h-4 mr-2" /> Add Application
        </Button>
        <Button onClick={() => refetch()}>
          <RefreshCw className="w-4 h-4 mr-2" /> Refresh
        </Button>
      </>
    ),
  });
  return (
    <div className="min-h-screen">
      <div className="lg:w-64 lg:static" />
      <main className="lg:pl-64">
        <div className="max-w-7xl mx-auto p-6 lg:p-8 space-y-6">
          {error && <div className="rounded-xl border border-flow-red/30 bg-flow-red/10 p-4 text-flow-red animate-fade-in-up">Could not load applications: {error}</div>}
          <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3"><Summary label="Total" value={summary?.total ?? jobs.length} /><Summary label="Active" value={summary?.active ?? active} tone="text-flow-navy-4" /><Summary label="Applied this week" value={summary?.applied_this_week ?? 0} tone="text-flow-navy-4" /><Summary label="Interviews" value={summary?.interviews ?? count("interview")} tone="text-yellow-300" /><Summary label="Offers" value={summary?.offers ?? count("offer")} tone="text-flow-green" /><Summary label="Overdue actions" value={summary?.overdue_actions ?? 0} tone="text-flow-red" /><Summary label="Deadlines ≤ 7d" value={summary?.deadlines_within_7_days ?? 0} tone="text-yellow-300" /></div>
          <NeedsAttention followUps={followUps} onEdit={(id) => { const job = jobs.find((item) => item.id === id); if (job) { setSelected(job); setModal("edit"); } }} />
          <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-lg p-4 mb-6 grid grid-cols-1 md:grid-cols-3 gap-3">
            <label className="relative">
              <Search className="absolute left-3 top-2.5 w-4 h-4 text-flow-muted" />
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search company or role" className="w-full bg-flow-bg/60 border border-flow-border/60 rounded-lg pl-9 pr-3 py-2 text-sm text-flow-text" />
            </label>
            <select value={status} onChange={(e) => setStatus(e.target.value)} className="bg-flow-bg/60 border border-flow-border/60 rounded-lg px-3 py-2 text-sm text-flow-text">
              <option value="all">All statuses
</option>{STATUSES.map((value) => <option key={value} value={value}>{labelStatus(value)}</option>)}
            </select>
            <select value={sort} onChange={(e) => setSort(e.target.value)} className="bg-flow-bg/60 border border-flow-border/60 rounded-lg px-3 py-2 text-sm text-flow-text">
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
              <option value="company">Company A-Z</option>
            </select>
          </div>
          <JobList
            jobs={filteredJobs}
            loading={loading}
            onStatusChange={async (job, newStatus) => { await updateJob(job.id, { status: newStatus }); }}
            onEdit={(job) => { setSelected(job); setModal("edit"); }}
            onDelete={remove}
            onComplete={async (job) => { await updateJob(job.id, { status: "withdrawn", next_action_at: null }); }}
            onSourceEdit={(job) => { setSelected(job); setModal("edit"); }}
          />
          <Modal isOpen={!!modal} onClose={closeModal} title={modal === "edit" ? "Edit Application" : "Add Application"}>
            <ApplicationForm job={selected} onSubmit={submit} onCancel={closeModal} />
          </Modal>
        </div>
      </main>
    </div>
);
}

function NeedsAttention({ followUps, onEdit }: { followUps: import("@/types").JobFollowUp[]; onEdit: (id: number) => void }) {
  const labels = { overdue_follow_up: "Follow-up overdue", upcoming_follow_up: "Follow-up due soon", upcoming_deadline: "Deadline approaching", stale_application: "No update for 7+ days" };
  const overdue = followUps.filter((item) => item.attention_type === "overdue_follow_up").length;
  return <section className="bg-flow-surface/60 border border-flow-border/60 rounded-lg p-5 mb-6"><div className="flex items-center justify-between gap-3 mb-4"><div><h2 className="text-lg font-semibold">Needs attention</h2><p className="text-flow-muted text-xs mt-1">Read-only follow-up queue</p></div>{overdue > 0 && <Badge variant="red">{overdue} overdue</Badge>}</div>{followUps.length === 0 ? <p className="text-flow-muted text-sm">No application follow-ups need attention right now.</p> : <div className="space-y-2">{followUps.slice(0, 10).map((item) => <div key={item.id} className="flex items-center justify-between gap-3 border-t border-flow-border/60 pt-3 first:border-t-0 first:pt-0"><div className="min-w-0"><p className="font-semibold truncate">{item.company} · {item.role}</p><p className="text-xs text-flow-muted">{labels[item.attention_type]} · {formatDate(item.attention_at)}</p></div><div className="flex items-center gap-2 shrink-0"><Badge variant={item.status === "offer" ? "green" : item.attention_type === "overdue_follow_up" ? "red" : "yellow"}>{labelStatus(item.status)}</Badge><button onClick={() => onEdit(item.id)} className="text-flow-navy-4 text-xs hover:underline">Edit</button></div></div>)}</div>}</section>;
}

function Summary({ label, value, tone = "text-flow-text" }: { label: string; value: number; tone?: string }) { return <div className="bg-flow-surface/60 border border-flow-border/60 rounded-lg p-4"><p className="text-xs uppercase tracking-wide text-flow-muted">{label}</p><p className={`text-2xl font-semibold mt-1 ${tone}`}>{value}</p></div>; }
function Detail({ label, value }: { label: string; value?: string | null }) { return <div><p className="text-xs text-flow-muted">{label}</p><p className="text-sm text-flow-text">{value || "—"}</p></div>; }

function labelStatus(status: string) { return status.charAt(0).toUpperCase() + status.slice(1); }
function dateSort(a?: string | null, b?: string | null) { if (!a && !b) return 0; if (!a) return 1; if (!b) return -1; return new Date(a).getTime() - new Date(b).getTime(); }
function formatDate(value?: string | null) { if (!value) return "—"; const date = new Date(value); return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString([], { dateStyle: "medium" }); }

function JobList({ jobs, loading, onStatusChange, onEdit, onDelete, onComplete, onSourceEdit }: { jobs: Job[]; loading: boolean; onStatusChange: (job: Job, status: Job["status"]) => void; onEdit: (job: Job) => void; onDelete: (job: Job) => void; onComplete: (job: Job) => void; onSourceEdit: (job: Job) => void }) { if (loading) return <div className="text-flow-muted">Loading applications…</div>; if (jobs.length === 0) return <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-10 text-center"><p className="text-flow-text text-lg">No applications found</p><p className="text-flow-muted mt-2">Add an application manually to start tracking your pipeline.</p></div>; return <div className="space-y-3">{jobs.map((job) => <ApplicationCard key={job.id} job={job} onEdit={() => onEdit(job)} onDelete={() => onDelete(job)} onStatus={(status) => onStatusChange(job, status)} onComplete={() => onComplete(job)} onSourceEdit={() => onSourceEdit(job)} />)}</div>; }
function ApplicationCard({ job, onEdit, onDelete, onStatus, onComplete, onSourceEdit }: { job: Job; onEdit: () => void; onDelete: () => void; onStatus: (status: Job["status"]) => void; onComplete: () => void; onSourceEdit?: () => void }) { return <article className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-5"><div className="flex items-start justify-between gap-4 flex-wrap"><div><h2 className="font-semibold text-lg">{job.role}</h2><p className="text-flow-muted">{job.company}{job.location ? ` · ${job.location}` : ""}</p></div><div className="flex items-center gap-2"><Badge variant={statusVariant[job.status]}>{labelStatus(job.status)}</Badge><Link href={`/jobs/${job.id}`} aria-label="View application" className="p-2 text-flow-muted hover:text-flow-navy-4"><Eye className="w-4 h-4" /></Link><button aria-label="Edit application" onClick={onEdit} className="p-2 text-flow-muted hover:text-flow-navy-4"><Pencil className="w-4 h-4" /></button><button aria-label="Delete application" onClick={onDelete} className="p-2 text-flow-muted hover:text-flow-red"><Trash2 className="w-4 h-4" /></button></div></div><div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-4 text-sm"><Detail label="Applied" value={formatDate(job.date_applied)} /><Detail label="Deadline" value={formatDate(job.deadline)} /><Detail label="Next action" value={formatDate(job.next_action_at)} /><Detail label="Source" value={job.source || "Manual"} /></div><div className="mt-4 flex items-center gap-2"><span className="text-flow-muted text-xs">Update status:</span><select value={job.status} onChange={(e) => onStatus(e.target.value as Job["status"])} className="bg-flow-bg/60 border border-flow-border/60 rounded px-2 py-1 text-xs text-flow-text">{STATUSES.map((value) => <option key={value} value={value}>{labelStatus(value)}</option>)}</select>{job.next_action_at && <button onClick={onComplete} className="text-flow-navy-4 text-xs hover:underline">Mark next action complete</button>}{(job.job_url || job.url) && <a href={job.job_url || job.url || "#"} target="_blank" rel="noreferrer" className="text-flow-navy-4 text-xs ml-auto">Open listing</a>}</div></article>; }
function ApplicationForm({ job, onSubmit, onCancel }: { job: Job | null; onSubmit: (data: Record<string, unknown>) => void; onCancel: () => void }) {
  const [form, setForm] = useState({ company: job?.company || "", role: job?.role || "", source: job?.source || "manual", status: job?.status || "saved", date_applied: job?.date_applied?.slice(0, 10) || "", deadline: job?.deadline?.slice(0, 10) || "", next_action_at: job?.next_action_at?.slice(0, 10) || "", job_url: job?.job_url || job?.url || "", location: job?.location || "", salary: job?.salary || "", notes: job?.notes || "" });
  const change = (key: string, value: string) => setForm((current) => ({ ...current, [key]: value }));
  return <form onSubmit={(event) => { event.preventDefault(); onSubmit(Object.fromEntries(Object.entries(form).map(([key, value]) => [key, value || null]))); }} className="space-y-3 max-h-[75vh] overflow-y-auto pr-1"><div className="grid grid-cols-2 gap-3"><Input label="Company" required value={form.company} onChange={(e) => change("company", e.target.value)} /><Input label="Role / title" required value={form.role} onChange={(e) => change("role", e.target.value)} /></div><div className="grid grid-cols-2 gap-3"><Input label="Source" value={form.source} onChange={(e) => change("source", e.target.value)} /><Input label="Location" value={form.location} onChange={(e) => change("location", e.target.value)} /></div><div className="grid grid-cols-2 gap-3"><DateInput label="Date applied" value={form.date_applied} onChange={(v) => change("date_applied", v)} /><DateInput label="Deadline" value={form.deadline} onChange={(v) => change("deadline", v)} /></div><div className="grid grid-cols-2 gap-3"><DateInput label="Next action" value={form.next_action_at} onChange={(v) => change("next_action_at", v)} /><label className="text-flow-muted text-sm">Status<select value={form.status} onChange={(e) => change("status", e.target.value)} className="mt-1 w-full bg-flow-bg/60 border border-flow-border/60 rounded-lg px-3 py-2 text-flow-text">{STATUSES.map((value) => <option key={value} value={value}>{labelStatus(value)}</option>)}</select></label></div><Input label="Job URL" type="url" value={form.job_url} onChange={(e) => change("job_url", e.target.value)} /><Input label="Salary" value={form.salary} onChange={(e) => change("salary", e.target.value)} /><label className="text-flow-muted text-sm">Notes<textarea value={form.notes} onChange={(e) => change("notes", e.target.value)} rows={3} className="mt-1 w-full bg-flow-bg/60 border border-flow-border/60 rounded-lg px-3 py-2 text-flow-text" /></label><div className="flex gap-3"><Button type="submit">{job ? "Save changes" : "Add application"}</Button><Button type="button" variant="secondary" onClick={onCancel}>Cancel</Button></div></form>;
}

function DateInput({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) { return <label className="text-flow-muted text-sm">{label}<input type="date" value={value} onChange={(e) => onChange(e.target.value)} className="mt-1 w-full bg-flow-bg/60 border border-flow-border/60 rounded-lg px-3 py-2 text-flow-text" /></label>; }


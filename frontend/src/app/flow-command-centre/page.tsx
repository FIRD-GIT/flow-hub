"use client";

import { LayoutDashboard, Users, Sparkles, MessageSquare, CheckCircle, XCircle, Clock } from "lucide-react";
import { useEffect, useState } from "react";
import { usePageMeta } from "@/components/layout/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Card } from "@/components/ui/Card";
import { useFlo } from "@/hooks/useFlo";

const statusVariant: Record<string, "green" | "yellow" | "red" | "gray" | "navy"> = {
  completed: "green",
  failed: "red",
  escalated: "yellow",
  cancelled: "gray",
  assigned: "gray",
  in_progress: "navy",
  pending: "gray",
};

export default function FlowCommandCentre() {
  const {
    tasks,
    departments,
    agents,
    selectedTask,
    loading,
    error,
    stats,
    listTasks,
    getTask,
    createTask,
    routeTask,
    escalateTask,
    completeTask,
    cancelTask,
    listDepartments,
    initializeDepartments,
    listAgents,
  } = useFlo();

  const [refreshKey, setRefreshKey] = useState(0);
  const [newTaskForm, setNewTaskForm] = useState({
    title: "",
    description: "",
    department: "clipping",
    priority: 1,
  });
  const [openModal, setOpenModal] = useState<"new" | "detail" | null>(null);
    const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const [confirmCancelId, setConfirmCancelId] = useState<number | null>(null);

  usePageMeta({ title: "FLO Command Centre" });

  useEffect(() => {
    Promise.all([listDepartments(), listTasks(), listAgents()]).catch((e) =>
      console.error("FLO Command Centre load error:", e)
    );
  }, [listDepartments, listTasks, listAgents, refreshKey]);

  const handleNewTaskSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTaskForm.title.trim()) return;
    createTask({
      title: newTaskForm.title,
      description: newTaskForm.description || undefined,
      department: newTaskForm.department || undefined,
      priority: Number(newTaskForm.priority),
      auto_route: true,
    }).then(() => {
      setNewTaskForm({ title: "", description: "", department: "clipping", priority: 1 });
      setOpenModal(null);
    });
  };

  const handleViewDetail = (id: number) => {
    getTask(id);
    setOpenModal("detail");
  };

  const refresh = () => setRefreshKey((k) => k + 1);

  const activeTaskList = stats.active > 0 ? tasks.filter((t) => stats.active > 0) : [];
  const tasksByPriority = {
    urgent: tasks.filter((t) => t.priority === 2 && t.status !== "completed" && t.status !== "failed" && t.status !== "cancelled"),
    high: tasks.filter((t) => t.priority === 1 && t.status !== "completed" && t.status !== "failed" && t.status !== "cancelled"),
    normal: tasks.filter((t) => t.priority === 0 && t.status !== "completed" && t.status !== "failed" && t.status !== "cancelled"),
  };

  return (
    <div className="min-h-screen bg-flow-bg text-flow-text">
      <div className="lg:w-64 lg:static" />
      <main className="lg:pl-64 min-h-screen">
        <div className="max-w-7xl mx-auto p-6 lg:p-8">
          {/* Header */}
          <header className="mb-8 animate-fade-in-up">
            <div className="flex items-center gap-3 mb-4">
              <div className="w-12 h-12 rounded-xl bg-gradient-navy flex items-center justify-center shadow-navy-glow">
                <LayoutDashboard className="w-6 h-6 text-white" />
              </div>
              <div>
                <h1 className="text-display-lg text-flow-text">FLO Command Centre</h1>
                <p className="text-label-md text-flow-muted mt-1">
                  Chief of Staff orchestration dashboard
                </p>
              </div>
            </div>
            <p className="text-body-md text-flow-muted max-w-2xl">
              Manage departments, agents, and the task queue that drives FLOW HUB&rsquo;s
              multi-agent workflow.
            </p>
          </header>

          {error && (
            <div className="rounded-xl border border-flow-red/30 bg-flow-red/10 p-4 mb-6 animate-fade-in-up">
              Could not load FLO data: {error}
            </div>
          )}

          {/* KPI Stats Row */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
            <Card>
              <div className="flex items-start gap-3">
                <div className="w-10 h-10 rounded-xl bg-flow-navy/20 flex items-center justify-center">
                  <Users className="w-5 h-5 text-flow-navy-4" />
                </div>
                <div>
                  <p className="text-xs uppercase tracking-wide text-flow-muted mb-1">Departments</p>
                  <div className="text-2xl font-bold text-flow-text">{departments.length}</div>
                </div>
              </div>
            </Card>
            <Card>
              <div className="flex items-start gap-3">
                <div className="w-10 h-10 rounded-xl bg-flow-green/20 flex items-center justify-center">
                  <CheckCircle className="w-5 h-5 text-flow-green" />
                </div>
                <div>
                  <p className="text-xs uppercase tracking-wide text-flow-muted mb-1">Active tasks</p>
                  <div className="text-2xl font-bold text-flow-text">{stats.active}</div>
                </div>
              </div>
            </Card>
            <Card>
              <div className="flex items-start gap-3">
                <div className="w-10 h-10 rounded-xl bg-flow-red/20 flex items-center justify-center">
                  <XCircle className="w-5 h-5 text-flow-red" />
                </div>
                <div>
                  <p className="text-xs uppercase tracking-wide text-flow-muted mb-1">Failed / cancelled</p>
                  <div className="text-2xl font-bold text-flow-text">
                    {stats.failed + stats.cancelled}
                  </div>
                </div>
              </div>
            </Card>
            <Card>
              <div className="flex items-start gap-3">
                <div className="w-10 h-10 rounded-xl bg-flow-navy/20 flex items-center justify-center">
                  <Sparkles className="w-5 h-5 text-flow-navy-4" />
                </div>
                <div>
                  <p className="text-xs uppercase tracking-wide text-flow-muted mb-1">Urgent pending</p>
                  <div className="text-2xl font-bold text-flow-text">{stats.urgent}</div>
                </div>
              </div>
            </Card>
          </div>

          {/* Main content */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* LEFT: Task Queue */}
            <div className="lg:col-span-2 bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6 space-y-4">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-lg font-semibold text-flow-text">Task Queue</h2>
                <div className="flex gap-2">
                  <Button
                    variant="secondary"
                    onClick={() => setOpenModal("new")}
                    className="text-sm px-3 py-1.5"
                  >
                    <MessageSquare className="w-3 h-3 mr-1" /> New task
                  </Button>
                  <Button
                    variant="secondary"
                    onClick={refresh}
                    className="text-sm px-3 py-1.5"
                  >
                    <Clock className="w-3 h-3 mr-1" /> Refresh
                  </Button>
                </div>
              </div>

              {loading ? (
                <div className="text-flow-muted py-8">Loading tasks…</div>
              ) : tasks.length === 0 ? (
                <div className="text-flow-muted text-sm py-8">No tasks in queue</div>
              ) : (
                <div className="space-y-3" id="task-list">
                  {[tasksByPriority.urgent, tasksByPriority.high, tasksByPriority.normal]
                    .flatMap((group, gi) =>
                      group.map((task) => (
                        <div
                          key={task.id}
                          className="p-4 rounded-xl border border-flow-border/40 bg-flow-surface/80"
                        >
                          <div className="flex items-center justify-between mb-2">
                            <h3 className="font-medium text-flow-text">{task.title}</h3>
                            <Badge variant={statusVariant[task.status] ?? "gray"}>
                              {task.status}
                            </Badge>
                            <span className="text-xs text-flow-muted">
                              {task.priority === 2 ? "🔥" : task.priority === 1 ? "⚡" : ""}
                            </span>
                          </div>
                          <p className="text-sm text-flow-muted line-clamp-2">
                            {task.description || ""}
                          </p>
                          <div className="flex items-center gap-2 text-xs text-flow-muted mb-3">
                            <span>Dept: {task.department || "—"}</span>
                            <span>Agent: {task.assigned_agent_id ? `A${task.assigned_agent_id}` : "unassigned"}</span>
                            <span>Created: {task.created_at ? task.created_at.slice(0, 16) : "—"}</span>
                          </div>
                          <div className="flex gap-1 text-xs">
                            {task.assigned_agent_id ? (
                              <>
                                <button
                                  onClick={() => handleViewDetail(task.id)}
                                  className="text-flow-navy-4 hover:underline px-1"
                                >
                                  View
                                </button>
                                <button
                                  onClick={() => setConfirmCancelId(task.id)}
                                  className="text-flow-red hover:underline px-1"
                                >
                                  Cancel
                                </button>
                              </>
                            ) : (
                              <>
                                <button
                                  onClick={() => routeTask(task.id)}
                                  className="text-flow-navy-4 hover:underline px-1"
                                >
                                  Route
                                </button>
                                <button
                                  onClick={() => escalateTask(task.id)}
                                  className="text-flow-yellow hover:underline px-1"
                                >
                                  Escalate
                                </button>
                                <button
                                  onClick={() => completeTask(task.id)}
                                  className="text-flow-green hover:underline px-1"
                                >
                                  Complete
                                </button>
                              </>
                            )}
                          </div>
                        </div>
                      ))
                    )}
                </div>
              )}

              {openModal === "new" && (
                <Card className="mt-4 p-6">
                  <h2 className="text-lg font-semibold text-flow-text mb-4">New Task</h2>
                  <form onSubmit={handleNewTaskSubmit}>
                    <div className="grid grid-cols-2 gap-3 mb-4">
                      <Input
                        label="Title"
                        value={newTaskForm.title}
                        onChange={(e) =>
                          setNewTaskForm({ ...newTaskForm, title: e.target.value })
                        }
                        required
                      />
                      <Input
                        label="Description"
                        value={newTaskForm.description || ""}
                        onChange={(e) =>
                          setNewTaskForm({ ...newTaskForm, description: e.target.value })
                        }
                      />
                      <select
                        value={newTaskForm.department}
                        onChange={(e) =>
                          setNewTaskForm({ ...newTaskForm, department: e.target.value })
                        }
                        className="bg-flow-bg/60 border border-flow-border/60 rounded-lg px-3 py-2 text-flow-text"
                      >
                        <option value="clipping">Clipping</option>
                        <option value="jobs">Jobs</option>
                        <option value="trading">Trading</option>
                        <option value="health">Health</option>
                        <option value="marketing">Marketing</option>
                        <option value="client_work">Client Work</option>
                        <option value="innovation">Innovation</option>
                      </select>
                      <select
                        value={String(newTaskForm.priority)}
                        onChange={(e) =>
                          setNewTaskForm({ ...newTaskForm, priority: Number(e.target.value) })
                        }
                        className="bg-flow-bg/60 border border-flow-border/60 rounded-lg px-3 py-2 text-flow-text"
                      >
                        <option value={0}>Normal (0)</option>
                        <option value={1}>High (1)</option>
                        <option value={2}>Urgent (2)</option>
                      </select>
                    </div>
                    <div className="flex gap-3">
                      <Button type="submit">Create task</Button>
                      <Button type="button" variant="secondary" onClick={() => setOpenModal(null)}>
                        Cancel
                      </Button>
                    </div>
                  </form>
                </Card>
              )}

              {openModal === "detail" && selectedTask && (
                <Card className="mt-4 p-6">
                  <div className="flex items-center justify-between mb-4">
                    <h2 className="text-lg font-semibold text-flow-text">Task Detail</h2>
                    <button
                      onClick={() => setOpenModal(null)}
                      className="text-flow-muted hover:text-flow-text transition-colors"
                    >
                      Close
                    </button>
                  </div>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm mb-4">
                    <div className="bg-flow-bg/60 p-3 rounded-lg">
                      <p className="text-xs uppercase text-flow-muted">Status</p>
                      <Badge variant={statusVariant[selectedTask.status] ?? "gray"}>
                        {selectedTask.status}
                      </Badge>
                    </div>
                    <div className="bg-flow-bg/60 p-3 rounded-lg">
                      <p className="text-xs uppercase text-flow-muted">Priority</p>
                      <div className="font-semibold">{selectedTask.priority}</div>
                    </div>
                    <div className="bg-flow-bg/60 p-3 rounded-lg">
                      <p className="text-xs uppercase text-flow-muted">Department</p>
                      <div className="font-semibold">{selectedTask.department || "—"}</div>
                    </div>
                    <div className="bg-flow-bg/60 p-3 rounded-lg">
                      <p className="text-xs uppercase text-flow-muted">Agent</p>
                      <div className="font-semibold">
                        {selectedTask.assigned_agent_id ? `A${selectedTask.assigned_agent_id}` : "unassigned"}
                      </div>
                    </div>
                  </div>
                  <div className="mb-4">
                    <p className="text-xs uppercase text-flow-muted mb-1">Description</p>
                    <p className="text-flow-text">{selectedTask.description || "—"}</p>
                  </div>
                  <div className="mb-4">
                    <p className="text-xs uppercase text-flow-muted mb-1">Activity history</p>
                    {selectedTask.activities.length === 0 ? (
                      <p className="text-flow-muted text-sm">No activity yet.</p>
                    ) : (
                      <div className="space-y-3" id="task-activity">
                        {selectedTask.activities.map((a) => (
                          <div key={a.id} className="flex items-start gap-3 text-sm border-t border-flow-border/60 pt-3 first:border-t-0 first:pt-0">
                            <span className="text-flow-muted w-14">{a.action}</span>
                            <div className="min-w-0">
                              <p className="text-flow-text">{a.details || "—"}</p>
                              <p className="text-xs text-flow-muted">
                                Agent {a.agent_id ?? "—"} ·
                                {a.timestamp ? a.timestamp.slice(0, 16) : "—"}
                              </p>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="flex gap-2">
                    {selectedTask.assigned_agent_id && (
                      <button
                        onClick={() => setConfirmCancelId(selectedTask.id)}
                        className="text-flow-red hover:underline"
                      >
                        Cancel task
                      </button>
                    )}
                    {!selectedTask.assigned_agent_id && (
                      <button onClick={() => routeTask(selectedTask.id)} className="text-flow-navy-4 hover:underline">
                        Route task
                      </button>
                    )}
                  </div>
                </Card>
              )}

              {confirmCancelId && (
                <Card className="mt-4 p-6">
                  <h2 className="text-lg font-semibold text-flow-text mb-3">Cancel Task</h2>
                  <p className="text-flow-muted mb-4">Cancel task #{confirmCancelId}?</p>
                  <div className="flex gap-2">
                    <Button
                      variant="danger"
                      onClick={() => cancelTask(confirmCancelId).then(() => setConfirmCancelId(null))}
                    >
                      Confirm cancel
                    </Button>
                    <Button variant="secondary" onClick={() => setConfirmCancelId(null)}>
                      Keep task
                    </Button>
                  </div>
                </Card>
              )}
            </div>

            {/* RIGHT: Departments + Agents */}
            <div className="space-y-4">
              <div>
                <h2 className="text-lg font-semibold text-flow-text mb-3">Departments</h2>
                <Button variant="secondary" onClick={initializeDepartments} className="text-sm mb-3">
                  <Clock className="w-3 h-3 mr-1" /> Initialize
                </Button>
                {departments.length === 0 && !loading ? (
                  <p className="text-flow-muted text-sm">No departments found. Click Initialize.</p>
                ) : (
                  <div className="space-y-2" id="department-list">
                    {departments.map((d) => (
                      <div key={d.id} className="p-3 rounded-xl border border-flow-border/60 bg-flow-surface/60 flex items-start justify-between">
                        <div className="min-w-0">
                          <div className="flex items-center gap-2 mb-1">
                            <h3 className="font-medium text-flow-text">{d.name}</h3>
                            <Badge variant="navy">{d.status}</Badge>
                          </div>
                          <p className="text-xs text-flow-muted">{d.description || "—"}</p>
                          <p className="text-xs text-flow-muted mt-1">
                            Head agent: {d.head_agent_id ? `A${d.head_agent_id}` : "none"}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <h2 className="text-lg font-semibold text-flow-text mb-3">Agents</h2>
                {agents.length === 0 ? (
                  <p className="text-flow-muted text-sm">No agents found.</p>
                ) : (
                  <div className="space-y-2" id="agent-list">
                    {agents.map((a) => (
                      <div key={a.id} className="p-3 rounded-xl border border-flow-border/60 bg-flow-surface/60 flex items-start justify-between">
                        <div className="min-w-0">
                          <div className="flex items-center gap-2 mb-1">
                            <h3 className="font-medium text-flow-text">{a.name}</h3>
                            <Badge variant="navy">{a.type}</Badge>
                          </div>
                          <p className="text-xs text-flow-muted">{a.department || "—"} · {a.status}</p>
                          <p className="text-xs text-flow-muted mt-1">
                            Tasks completed: {a.tasks_completed} ·
                            Success rate: {a.success_rate}%
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}

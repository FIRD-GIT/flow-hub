"use client";

import { useCallback, useMemo, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type FloTaskStatus =
  | "pending"
  | "assigned"
  | "in_progress"
  | "escalated"
  | "completed"
  | "failed"
  | "cancelled";

export interface FloTask {
  id: number;
  title: string;
  description: string | null;
  status: FloTaskStatus;
  priority: number;
  department: string | null;
  assigned_agent_id: number | null;
  created_by_id: number | null;
  parent_id: number | null;
  payload: string | null;
  result: string | null;
  error_message: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface FloActivity {
  id: number;
  action: string;
  details: string | null;
  agent_id: number | null;
  timestamp: string | null;
}

export interface FloTaskDetail extends FloTask {
  activities: FloActivity[];
}

export interface FloDepartment {
  id: number;
  name: string;
  description: string | null;
  head_agent_id: number | null;
  status: string;
}

export interface FloAgent {
  id: number;
  name: string;
  type: "chief" | "department" | "specialist" | "civilian";
  department: string | null;
  status: string;
  last_active: string | null;
  tasks_completed: number;
  success_rate: number;
  created_at: string;
  updated_at: string;
  capabilities: string | null;
}

async function call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}/api/flo${path}`, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`FLO API ${method} ${path} failed (${res.status}): ${text.slice(0, 300)}`);
  }
  return (await res.json()) as T;
}

export function useFlo() {
  const [tasks, setTasks] = useState<FloTask[]>([]);
  const [departments, setDepartments] = useState<FloDepartment[]>([]);
  const [agents, setAgents] = useState<FloAgent[]>([]);
  const [selectedTask, setSelectedTask] = useState<FloTaskDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const listTasks = useCallback(async (status?: string, department?: string) => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (status && status !== "all") params.set("status", status);
      if (department && department !== "all") params.set("department", department);
      const qs = params.toString();
      const data = await call<FloTask[]>("GET", `/tasks${qs ? `?${qs}` : ""}`);
      setTasks(data);
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  const getTask = useCallback(async (id: number) => {
    setError(null);
    try {
      const data = await call<FloTaskDetail>("GET", `/tasks/${id}`);
      setSelectedTask(data);
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, []);

  const createTask = useCallback(async (data: {
    title: string;
    description?: string;
    department?: string;
    priority?: number;
    payload?: Record<string, unknown>;
    auto_route?: boolean;
  }) => {
    setError(null);
    try {
      const task = await call<FloTaskDetail>("POST", "/tasks", data);
      setTasks((prev) => [task, ...prev]);
      return task;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, []);

  const routeTask = useCallback(async (id: number) => {
    setError(null);
    try {
      const result = await call<{ success: boolean; task_id: number; assigned_agent_id: number; assigned_agent_name: string; department: string }>("POST", `/tasks/${id}/route`);
      if (result.success) await listTasks();
      return result;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, [listTasks]);

  const escalateTask = useCallback(async (id: number, specialistId?: number) => {
    setError(null);
    try {
      const params = specialistId ? `?specialist_id=${specialistId}` : "";
      const result = await call<{ success: boolean; task_id: number; specialist_id: number; specialist_name: string }>("POST", `/tasks/${id}/escalate${params}`);
      if (result.success) await listTasks();
      return result;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, [listTasks]);

  const completeTask = useCallback(async (id: number, result?: Record<string, unknown>, success = true) => {
    setError(null);
    try {
      const res = await call<{ success: boolean; task_id: number; status: string }>("POST", `/tasks/${id}/complete`, { result, success });
      if (res.success) await listTasks();
      return res;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, [listTasks]);

  const cancelTask = useCallback(async (id: number, reason?: string) => {
    setError(null);
    try {
      const params = reason ? `?reason=${encodeURIComponent(reason)}` : "";
      const res = await call<{ success: boolean; task_id: number; status: string }>("POST", `/tasks/${id}/cancel${params}`);
      if (res.success) await listTasks();
      return res;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, [listTasks]);

  const listDepartments = useCallback(async () => {
    setError(null);
    try {
      const data = await call<FloDepartment[]>("GET", "/departments");
      setDepartments(data);
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, []);

  const initializeDepartments = useCallback(async () => {
    setError(null);
    try {
      const data = await call<FloDepartment[]>("POST", "/departments/initialize");
      setDepartments(data);
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, []);

  const listAgents = useCallback(async (department?: string) => {
    setError(null);
    try {
      const params = new URLSearchParams();
      if (department && department !== "all") params.set("department", department);
      const qs = params.toString();
      const res = await fetch(`${API_BASE}/api/agents${qs ? `?${qs}` : ""}`);
      if (!res.ok) {
        const text = await res.text().catch(() => "");
        throw new Error(`GET /api/agents failed (${res.status}): ${text.slice(0, 200)}`);
      }
      const data = (await res.json()) as FloAgent[];
      setAgents(data);
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, []);

  const stats = useMemo(() => {
    const active = tasks.filter((t) => ["pending", "assigned", "in_progress", "escalated"].includes(t.status)).length;
    const completed = tasks.filter((t) => t.status === "completed").length;
    const failed = tasks.filter((t) => t.status === "failed").length;
    const cancelled = tasks.filter((t) => t.status === "cancelled").length;
    const urgent = tasks.filter((t) => t.priority === 2 && ["pending", "assigned", "in_progress", "escalated"].includes(t.status)).length;
    return { total: tasks.length, active, completed, failed, cancelled, urgent };
  }, [tasks]);

  return {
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
  };
}

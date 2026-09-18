import { Bot, CheckCircle, AlertTriangle, XCircle } from "lucide-react";
import { Badge } from "../ui/Badge";

interface AgentCardProps {
  name: string;
  type: string;
  department?: string;
  status: "active" | "inactive";
  health: "green" | "yellow" | "red";
  tasksCompleted: number;
  successRate: number;
}

const healthConfig = {
  green: { icon: CheckCircle, color: "text-flow-green" },
  yellow: { icon: AlertTriangle, color: "text-yellow-400" },
  red: { icon: XCircle, color: "text-flow-red" },
};

export function AgentCard({
  name,
  type,
  department,
  status,
  health,
  tasksCompleted,
  successRate,
}: AgentCardProps) {
  const healthCfg = healthConfig[health];
  const HealthIcon = healthCfg.icon;

  return (
    <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-4">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <Bot className="w-5 h-5 text-flow-navy-4" />
          <span className="font-semibold">{name}</span>
        </div>
        <HealthIcon className={`w-5 h-5 ${healthCfg.color}`} />
      </div>

      <div className="flex items-center gap-2 mb-3">
        <Badge variant="blue">{type}</Badge>
        {department && <Badge variant="gray">{department}</Badge>}
        <Badge variant={status === "active" ? "green" : "gray"}>{status}</Badge>
      </div>

      <div className="flex items-center gap-4 text-flow-muted text-sm">
        <span>Tasks: {tasksCompleted}</span>
        <span>Success: {successRate.toFixed(0)}%</span>
      </div>
    </div>
  );
}

import { CheckCircle, AlertTriangle, XCircle } from "lucide-react";

interface HealthCardProps {
  serviceName: string;
  serviceType: string;
  status: "green" | "yellow" | "red";
  responseTime?: number;
  lastCheck: string;
}

const statusConfig = {
  green: {
    icon: CheckCircle,
    color: "text-flow-green",
    label: "Healthy",
  },
  yellow: {
    icon: AlertTriangle,
    color: "text-yellow-400",
    label: "Degraded",
  },
  red: {
    icon: XCircle,
    color: "text-flow-red",
    label: "Down",
  },
};

export function HealthCard({
  serviceName,
  serviceType,
  status,
  responseTime,
  lastCheck,
}: HealthCardProps) {
  const config = statusConfig[status];
  const Icon = config.icon;

  return (
    <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-4">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="font-semibold">{serviceName}</h3>
          <p className="text-flow-muted text-sm">{serviceType}</p>
        </div>
        <div className={`flex items-center gap-1 ${config.color}`}>
          <Icon className="w-5 h-5" />
          <span className="text-sm font-medium">{config.label}</span>
        </div>
      </div>

      <div className="flex items-center gap-4 mt-3 text-flow-muted text-xs">
        {responseTime && <span>{responseTime.toFixed(0)}ms</span>}
        <span>Last check: {lastCheck}</span>
      </div>
    </div>
  );
}

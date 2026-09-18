import { Briefcase, Calendar, Building2 } from "lucide-react";
import { Badge } from "../ui/Badge";

interface JobCardProps {
  company: string;
  role: string;
  dateApplied: string;
  status: "active" | "pending" | "rejected";
  source: string;
}

const statusVariant = {
  active: "green" as const,
  pending: "yellow" as const,
  rejected: "red" as const,
};

export function JobCard({ company, role, dateApplied, status, source }: JobCardProps) {
  return (
    <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-4">
      <div className="flex items-start justify-between">
        <div>
          <h3 className="font-semibold">{role}</h3>
          <div className="flex items-center gap-2 text-flow-muted text-sm mt-1">
            <Building2 className="w-4 h-4" />
            <span>{company}</span>
          </div>
        </div>
        <Badge variant={statusVariant[status]}>{status}</Badge>
      </div>

      <div className="flex items-center gap-4 mt-3 text-flow-muted text-sm">
        <div className="flex items-center gap-1">
          <Calendar className="w-4 h-4" />
          <span>{dateApplied}</span>
        </div>
        <span className="text-xs bg-flow-surface-2 px-2 py-0.5 rounded">{source}</span>
      </div>
    </div>
  );
}

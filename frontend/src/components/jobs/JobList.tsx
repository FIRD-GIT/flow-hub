import { JobCard } from "./JobCard";

interface Job {
  id: number;
  company: string;
  role: string;
  date_applied: string;
  status: "active" | "pending" | "rejected";
  source: string;
}

interface JobListProps {
  jobs: Job[];
}

export function JobList({ jobs }: JobListProps) {
  if (jobs.length === 0) {
    return (
      <div className="text-center py-12 text-flow-muted">
        No job applications yet. Add your first application!
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {jobs.map((job) => (
        <JobCard
          key={job.id}
          company={job.company}
          role={job.role}
          dateApplied={job.date_applied}
          status={job.status}
          source={job.source}
        />
      ))}
    </div>
  );
}

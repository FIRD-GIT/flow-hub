import { useState } from "react";
import { Button } from "../ui/Button";
import { Input } from "../ui/Input";

interface JobFormProps {
  onSubmit: (data: {
    company: string;
    role: string;
    source: string;
    date_applied: string;
  }) => void;
  onCancel: () => void;
}

export function JobForm({ onSubmit, onCancel }: JobFormProps) {
  const [company, setCompany] = useState("");
  const [role, setRole] = useState("");
  const [source, setSource] = useState("manual");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onSubmit({
      company,
      role,
      source,
      date_applied: new Date().toISOString(),
    });
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <Input
        label="Company"
        value={company}
        onChange={(e) => setCompany(e.target.value)}
        placeholder="Google"
        required
      />
      <Input
        label="Role"
        value={role}
        onChange={(e) => setRole(e.target.value)}
        placeholder="Software Engineer"
        required
      />
      <div>
        <label className="block text-flow-muted text-sm mb-1">Source</label>
        <select
          value={source}
          onChange={(e) => setSource(e.target.value)}
          className="w-full bg-flow-bg border border-flow-border/60 rounded-lg px-4 py-2 text-flow-text focus:outline-none focus:border-flow-navy-3"
        >
          <option value="manual">Manual</option>
          <option value="adzuna">Adzuna</option>
          <option value="reed">Reed</option>
          <option value="github_jobs">GitHub Jobs</option>
          <option value="gradcracker">GradCracker</option>
          <option value="indeed">Indeed</option>
        </select>
      </div>
      <div className="flex gap-3">
        <Button type="submit">Add Job</Button>
        <Button type="button" variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

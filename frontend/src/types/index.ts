export interface Job {
  id: number;
  company: string;
  role: string;
  date_applied?: string | null;
  status: "saved" | "applied" | "assessment" | "interview" | "offer" | "rejected" | "withdrawn";
  interview_dates?: string | null;
  notes?: string | null;
  source: string;
  url?: string | null;
  job_url?: string | null;
  salary?: string | null;
  location?: string | null;
  deadline?: string | null;
  next_action_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface JobSummary {
  total: number;
  active: number;
  applied_this_week: number;
  interviews: number;
  offers: number;
  overdue_actions: number;
  deadlines_within_7_days: number;
  counts_by_status: Record<string, number>;
  upcoming_followups: number;
}

export interface JobActivity {
  id: number;
  action: string;
  details: string;
  timestamp: string;
  success: boolean;
}

export type JobAttentionType = "overdue_follow_up" | "upcoming_follow_up" | "upcoming_deadline" | "stale_application";

export interface JobFollowUp {
  id: number;
  company: string;
  role: string;
  status: Job["status"];
  next_action_at?: string | null;
  deadline?: string | null;
  date_applied?: string | null;
  attention_type: JobAttentionType;
  attention_at?: string | null;
  notes?: string | null;
}

export interface Trade {
  id: number;
  symbol: string;
  signal_type: "long" | "short";
  entry_price: number;
  stop_loss: number;
  take_profit: number;
  exit_price?: number | null;
  outcome?: "win" | "loss" | "breakeven" | null;
  pnl_percent?: number | null;
  pnl_usd?: number | null;
  timestamp: string;
  strategy: string;
  smc_reasons?: string | null;
  created_at: string;
}

export interface Signal {
  id: number;
  symbol: string;
  signal_type: "long" | "short";
  entry: number;
  stop_loss: number;
  take_profit: number;
  confidence: number;
  timestamp: string;
  outcome: "pending" | "won" | "lost" | "expired" | "cancelled";
  smc_reasons?: string | null;
  created_at: string;
}

export interface TradingPerformanceSummary {
  total_signals: number;
  pending_signals: number;
  resolved_signals: number;
  won_signals: number;
  lost_signals: number;
  expired_signals: number;
  win_rate_percent: number;
  latest_signal_at: string | null;
  latest_resolved_at: string | null;
  note: string;
}

export interface Agent {
  id: number;
  name: string;
  type: "chief" | "department" | "specialist" | "civilian";
  department?: string | null;
  status: "active" | "inactive";
  last_active?: string | null;
  tasks_completed: number;
  success_rate: number;
  created_at: string;
  updated_at: string;
}

export interface HealthCheck {
  id: number;
  service_name: string;
  service_type: string;
  status: "green" | "yellow" | "red";
  last_check: string;
  response_time_ms?: number | null;
  error_message?: string | null;
  uptime_percent: number;
  created_at: string;
}

export interface ActivityLog {
  id: number;
  agent_id?: number | null;
  action: string;
  details?: string | null;
  timestamp: string;
  success: boolean;
}

// Discovery types
export interface Opportunity {
  id: number;
  company: string;
  title: string;
  url?: string | null;
  source: string;
  external_id: string;
  location?: string | null;
  department?: string | null;
  posted_at?: string | null;
  discovered_at?: string | null;
  match_reason?: string | null;
  status: "new" | "reviewing" | "saved" | "dismissed" | "converted";
  raw_description?: string | null;
}

export interface OpportunityConverted {
  id: number;
  company: string;
  role: string;
  url?: string | null;
  source: string;
  location?: string | null;
  status: string;
  job_id: number;
}

export interface RefreshCounters {
  fetched: number;
  inserted: number;
  skipped_existing: number;
  skipped_no_match: number;
  malformed: number;
  boards: number;
}

export interface DiscoverySourceStatus {
  greenhouse_boards: string[];
  greenhouse_count: number;
  allowlist_file: string;
  allowlist_override?: string | null;
}

// Email update types
export interface EmailUpdate {
  id: number;
  job_id?: number | null;
  message_id: string;
  thread_id?: string | null;
  sender?: string | null;
  subject?: string | null;
  received_at?: string | null;
  detected_category: string;
  proposed_status?: string | null;
  confidence?: string | null;
  rationale?: string | null;
  review_status: string;
  discovered_at?: string | null;
}

export interface EmailSyncResult {
  checked: number;
  suggestions_created: number;
  jobs_created?: number;
  jobs_updated?: number;
  message: string;
}

export interface EmailScanResult {
  checked: number;
  suggestions_created: number;
  jobs_created: number;
  jobs_updated: number;
  message: string;
}


export interface BacktestReport {
  status: 'PASS' | 'PASS (conditional)' | 'FAIL' | 'FAIL (insufficient data)';
  holdout_trades: number;
  holdout_net_pnl: number;
  holdout_profit_factor: number;
  holdout_max_drawdown: number;
  monte_carlo_png?: string;
  png_available: boolean;
}

export interface GmailSetupStatus {
  configured: boolean;
  client_id_present: boolean;
  client_secret_present: boolean;
  refresh_token_present: boolean;
  label?: string | null;
  setup_steps: string[];
}


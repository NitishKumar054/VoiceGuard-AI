export type NavPage =
  | "overview"
  | "conversations"
  | "batch"
  | "policies"
  | "reports"
  | "audit"
  | "settings";

export interface ViolationFinding {
  id?: number;
  category: string;
  severity: "low" | "medium" | "high" | "critical";
  confidence: number;
  is_confirmed: boolean;
  evidence_masked: string;
  start_char: number;
  end_char: number;
  policy_code: string;
  policy_name: string;
  recommended_action: string;
  reason?: string;
}

export interface PIIMatch {
  pii_type: string;
  value_masked: string;
  start_char: number;
  end_char: number;
  confidence: number;
  is_confirmed: boolean;
  severity: string;
  validation_method: string;
}

export interface AnalyzeResponse {
  call_id: string;
  agent_id: string;
  channel: string;
  data_source: string;
  policy_version: string;
  risk_score: number;
  severity: "low" | "medium" | "high" | "critical";
  status: "compliant" | "flagged" | "review_needed";
  masked_transcript: string;
  confirmed_violations: ViolationFinding[];
  uncertain_signals: ViolationFinding[];
  pii_matches: PIIMatch[];
  recommended_action: string;
  alert_required: boolean;
  processing_time_ms: number;
  idempotent_hit: boolean;
}

export interface OverviewMetrics {
  total_calls: number;
  policy_violations: number;
  compliant_calls: number;
  review_needed_calls: number;
  compliance_rate: number;
  violation_rate: number;
  avg_risk_score: number;
  avg_processing_ms: number;
  sla_latency_ms: number;
  unacknowledged_alerts: number;
  synthetic_calls_count: number;
  production_calls_count: number;
  risk_distribution: {
    low: number;
    medium: number;
    high: number;
  };
  violation_trends: Array<{
    date: string;
    label: string;
    violations: number;
    total_calls: number;
    avg_risk_score: number;
  }>;
  violation_categories: Array<{
    category: string;
    count: number;
    percentage: number;
  }>;
  recent_flagged_calls: Array<{
    id: number;
    call_id: string;
    timestamp: string;
    violation_type: string;
    risk_score: number;
    severity: string;
    status: string;
    data_source: string;
  }>;
}

export interface CallSummary {
  id: number;
  call_id: string;
  agent_id: string;
  channel: string;
  data_source: string;
  timestamp: string;
  duration_seconds: number;
  processing_time_ms: number;
  risk_score: number;
  severity: string;
  status: string;
  primary_issue: string;
  action_taken: string;
}

export interface CallDetail {
  call_id: string;
  agent_id: string;
  channel: string;
  data_source: string;
  timestamp: string;
  duration_seconds: number;
  processing_time_ms: number;
  risk_score: number;
  severity: string;
  status: string;
  policy_version: string;
  masked_transcript: string;
  action_taken: string;
  confirmed_violations: ViolationFinding[];
  uncertain_signals: ViolationFinding[];
}

export interface SampleCall {
  call_id: string;
  agent_id: string;
  channel: string;
  data_source: string;
  duration_seconds: number;
  timestamp: string;
  transcript: string;
}

export interface BatchFailure {
  row_index: number;
  call_id: string | null;
  error_type: string;
  error_message: string;
  raw_preview_masked: string;
}

export interface BatchJob {
  batch_id: string;
  filename: string;
  source_type: string;
  data_source: string;
  status: string;
  total_records: number;
  processed_records: number;
  succeeded_records: number;
  failed_records: number;
  flagged_records: number;
  avg_risk_score: number;
  duration_ms: number;
  created_at: string;
  completed_at: string | null;
  failures?: BatchFailure[];
  throughput_calls_per_sec?: number;
  p50_latency_ms?: number;
  p95_latency_ms?: number;
  p99_latency_ms?: number;
  memory_rss_mb?: number;
}

export interface PolicyRule {
  id: number;
  policy_code: string;
  name: string;
  category: string;
  description: string;
  severity: "low" | "medium" | "high" | "critical";
  weight: number;
  is_mandatory: boolean;
  enabled: boolean;
  keywords: string[];
  recommended_action: string;
  updated_at: string;
}

export interface InvariantItem {
  invariant_id: string;
  invariant_name: string;
  assumption: string;
  limitation: string;
  passed: boolean | null;
  details: string;
  checked_at?: string | null;
}

export interface AuditLogItem {
  id: number;
  call_id: string;
  timestamp: string;
  primary_issue: string;
  detected_issues: Array<{
    category: string;
    severity: string;
    confidence: number;
    is_confirmed: boolean;
    policy_code: string;
  }>;
  severity: string;
  risk_score: number;
  supporting_evidence: string;
  action_taken: string;
  data_source: string;
  policy_version: string;
}

export interface AlertItem {
  id: number;
  call_id: string;
  severity: string;
  category: string;
  message: string;
  acknowledged: boolean;
  created_at: string;
}

export interface HealthStatus {
  status: string;
  service: string;
  version: string;
  uptime_seconds: number;
  uptime_percentage: number;
  total_calls_stored: number;
  active_policies: number;
  avg_latency_ms: number;
  sla_latency_ms: number;
  estimated_calls_per_min: number;
}

export interface RuntimeSettings {
  sla_latency_ms: number;
  medium_risk_threshold: number;
  high_risk_threshold: number;
  confirmed_confidence_threshold: number;
  mask_exports: boolean;
  alert_on_high_severity: boolean;
  policy_version: string;
}

export interface ReportsAnalytics extends OverviewMetrics {
  performance: {
    sample_size: number;
    avg_latency_ms: number;
    p50_latency_ms: number;
    p95_latency_ms: number;
    p99_latency_ms: number;
    sla_target_ms: number;
    within_sla: boolean;
  };
}

import type {
  AlertItem,
  AnalyzeResponse,
  AuditLogItem,
  BatchJob,
  CallDetail,
  CallSummary,
  HealthStatus,
  InvariantItem,
  OverviewMetrics,
  PolicyRule,
  ReportsAnalytics,
  RuntimeSettings,
  SampleCall,
} from "../types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export const api = {
  getOverview(params: { days: number; dataSource: string; search?: string }): Promise<OverviewMetrics> {
    const qs = new URLSearchParams({
      days: String(params.days),
      data_source: params.dataSource,
    });
    if (params.search) qs.set("search", params.search);
    return request<OverviewMetrics>(`/api/overview?${qs.toString()}`);
  },

  getHealth(): Promise<HealthStatus> {
    return request<HealthStatus>("/api/health");
  },

  getSamples(): Promise<{ samples: SampleCall[] }> {
    return request<{ samples: SampleCall[] }>("/api/samples");
  },

  analyzeCall(payload: {
    call_id: string;
    transcript: string;
    agent_id?: string;
    channel?: string;
    data_source?: "production" | "uploaded" | "synthetic";
  }): Promise<AnalyzeResponse> {
    return request<AnalyzeResponse>("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  getCalls(params: {
    dataSource?: string;
    status?: string;
    severity?: string;
    search?: string;
    limit?: number;
  }): Promise<{ items: CallSummary[]; count: number }> {
    const qs = new URLSearchParams();
    if (params.dataSource) qs.set("data_source", params.dataSource);
    if (params.status) qs.set("status", params.status);
    if (params.severity) qs.set("severity", params.severity);
    if (params.search) qs.set("search", params.search);
    if (params.limit) qs.set("limit", String(params.limit));
    return request<{ items: CallSummary[]; count: number }>(`/api/calls?${qs.toString()}`);
  },

  getCallDetail(callId: string): Promise<CallDetail> {
    return request<CallDetail>(`/api/calls/${encodeURIComponent(callId)}`);
  },

  uploadBatch(file: File): Promise<BatchJob> {
    const fd = new FormData();
    fd.append("file", file);
    return request<BatchJob>("/api/batch/upload", {
      method: "POST",
      body: fd,
    });
  },

  simulateSynthetic(payload: { count: number; seed: number; persist_to_db: boolean }): Promise<BatchJob> {
    return request<BatchJob>("/api/batch/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  getBatchJobs(): Promise<{ jobs: BatchJob[] }> {
    return request<{ jobs: BatchJob[] }>("/api/batch/jobs");
  },

  getBatchJob(batchId: string): Promise<BatchJob> {
    return request<BatchJob>(`/api/batch/jobs/${encodeURIComponent(batchId)}`);
  },

  getPolicies(): Promise<{ policies: PolicyRule[] }> {
    return request<{ policies: PolicyRule[] }>("/api/policies");
  },

  createPolicy(payload: {
    policy_code: string;
    name: string;
    category: string;
    description: string;
    severity: "low" | "medium" | "high" | "critical";
    weight: number;
    keywords: string[];
    recommended_action: string;
  }): Promise<PolicyRule> {
    return request<PolicyRule>("/api/policies", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  updatePolicy(
    policyCode: string,
    payload: { enabled?: boolean; weight?: number; severity?: string; description?: string }
  ): Promise<PolicyRule> {
    return request<PolicyRule>(`/api/policies/${encodeURIComponent(policyCode)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  getInvariants(): Promise<{
    last_run_id: string | null;
    last_checked_at: string | null;
    invariants: InvariantItem[];
  }> {
    return request("/api/invariants");
  },

  verifyInvariants(): Promise<{
    run_id: string;
    all_passed: boolean;
    passed_count: number;
    total_count: number;
    invariants: InvariantItem[];
  }> {
    return request("/api/invariants/verify", { method: "POST" });
  },

  getReportsAnalytics(dataSource = "all"): Promise<ReportsAnalytics> {
    return request<ReportsAnalytics>(
      `/api/reports/analytics?data_source=${encodeURIComponent(dataSource)}`
    );
  },

  getAuditLogs(params: {
    severity?: string;
    dataSource?: string;
    search?: string;
    limit?: number;
  }): Promise<{ items: AuditLogItem[]; count: number }> {
    const qs = new URLSearchParams();
    if (params.severity) qs.set("severity", params.severity);
    if (params.dataSource) qs.set("data_source", params.dataSource);
    if (params.search) qs.set("search", params.search);
    if (params.limit) qs.set("limit", String(params.limit));
    return request<{ items: AuditLogItem[]; count: number }>(`/api/audit-logs?${qs.toString()}`);
  },

  getAlerts(): Promise<{ alerts: AlertItem[] }> {
    return request<{ alerts: AlertItem[] }>("/api/alerts");
  },

  acknowledgeAlert(alertId: number): Promise<{ id: number; acknowledged: boolean }> {
    return request(`/api/alerts/${alertId}/acknowledge`, { method: "POST" });
  },

  getSettings(): Promise<RuntimeSettings> {
    return request<RuntimeSettings>("/api/settings");
  },

  updateSettings(payload: Partial<RuntimeSettings>): Promise<RuntimeSettings> {
    return request<RuntimeSettings>("/api/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
};

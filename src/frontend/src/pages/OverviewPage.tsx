import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BarChart2,
  CheckCircle2,
  ChevronRight,
  Clock,
  PhoneCall,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { OverviewMetrics } from "../types";
import { SeverityBadge, SourceBadge, StatusBadge } from "../components/StatusBadges";

interface OverviewPageProps {
  metrics: OverviewMetrics | null;
  loading: boolean;
  onInspectCall: (callId: string) => void;
  onViewAllCalls: () => void;
}

const DONUT_COLORS = ["#10B981", "#F59E0B", "#EF4444"];

export function OverviewPage({
  metrics,
  loading,
  onInspectCall,
  onViewAllCalls,
}: OverviewPageProps) {
  const [trendMode, setTrendMode] = useState<"violations" | "risk">("violations");

  if (loading && !metrics) {
    return (
      <div className="p-8 text-sm text-slate-500">Loading VoiceGuard safety telemetry...</div>
    );
  }

  const data = metrics ?? {
    total_calls: 0,
    policy_violations: 0,
    compliant_calls: 0,
    review_needed_calls: 0,
    compliance_rate: 100,
    violation_rate: 0,
    avg_risk_score: 0,
    avg_processing_ms: 0,
    sla_latency_ms: 200,
    unacknowledged_alerts: 0,
    synthetic_calls_count: 0,
    production_calls_count: 0,
    risk_distribution: { low: 0, medium: 0, high: 0 },
    violation_trends: [],
    violation_categories: [],
    recent_flagged_calls: [],
  };

  const totalDist =
    data.risk_distribution.low + data.risk_distribution.medium + data.risk_distribution.high;

  const pieData = [
    { name: "Low Risk", value: data.risk_distribution.low },
    { name: "Medium Risk", value: data.risk_distribution.medium },
    { name: "High Risk", value: data.risk_distribution.high },
  ];

  const topCategory = data.violation_categories[0];
  const withinSla = data.avg_processing_ms <= data.sla_latency_ms;

  return (
    <div className="space-y-5">
      {/* Explicit Traffic Provenance Notice */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 bg-white border border-slate-200/80 rounded-xl text-xs text-slate-600">
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-blue-600" />
          <span>
            <strong className="text-slate-800">Dataset Provenance:</strong>{" "}
            {data.synthetic_calls_count.toLocaleString()} synthetic simulation records &middot;{" "}
            {data.production_calls_count.toLocaleString()} production / uploaded records
          </span>
        </div>
        {data.unacknowledged_alerts > 0 && (
          <span className="inline-flex items-center gap-1.5 text-rose-700 font-medium">
            <AlertTriangle className="w-3.5 h-3.5" />
            {data.unacknowledged_alerts} unacknowledged high-severity alert(s)
          </span>
        )}
      </div>

      {/* Top KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200/80 p-4 flex items-start justify-between">
          <div>
            <div className="text-[12.5px] font-medium text-slate-500">Total Calls Analyzed</div>
            <div className="text-[26px] font-bold text-slate-900 mt-1 tabular-nums">
              {data.total_calls.toLocaleString()}
            </div>
            <div className="text-[11.5px] text-slate-500 mt-1">
              {data.review_needed_calls} pending human review
            </div>
          </div>
          <div className="h-10 w-10 rounded-full bg-blue-50 text-blue-600 flex items-center justify-center shrink-0">
            <PhoneCall className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200/80 p-4 flex items-start justify-between">
          <div>
            <div className="text-[12.5px] font-medium text-slate-500">Policy Violations</div>
            <div className="text-[26px] font-bold text-slate-900 mt-1 tabular-nums">
              {data.policy_violations.toLocaleString()}
            </div>
            <div className="text-[11.5px] text-rose-600 font-medium mt-1">
              {data.violation_rate}% of analyzed calls
            </div>
          </div>
          <div className="h-10 w-10 rounded-full bg-rose-50 text-rose-600 flex items-center justify-center shrink-0">
            <ShieldAlert className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200/80 p-4 flex items-start justify-between">
          <div>
            <div className="text-[12.5px] font-medium text-slate-500">Compliant Calls</div>
            <div className="text-[26px] font-bold text-slate-900 mt-1 tabular-nums">
              {data.compliant_calls.toLocaleString()}
            </div>
            <div className="text-[11.5px] text-emerald-600 font-medium mt-1">
              {data.compliance_rate}% compliance rate
            </div>
          </div>
          <div className="h-10 w-10 rounded-full bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0">
            <CheckCircle2 className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200/80 p-4 flex items-start justify-between">
          <div>
            <div className="text-[12.5px] font-medium text-slate-500">Avg. Risk Score</div>
            <div className="text-[26px] font-bold text-slate-900 mt-1 tabular-nums">
              {data.avg_risk_score.toFixed(2)}
            </div>
            <div className="text-[11.5px] text-slate-500 mt-1">
              Bounded [0.00 &ndash; 1.00]
            </div>
          </div>
          <div className="h-10 w-10 rounded-full bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
            <BarChart2 className="w-5 h-5" />
          </div>
        </div>
      </div>

      {/* Middle Row: Violation Trend + Risk Distribution + Violation Categories */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Violation Trend */}
        <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200/80 p-5">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <TrendingUp className="w-4 h-4 text-blue-600" />
              <h2 className="text-[14.5px] font-semibold text-slate-900">Violation Trend</h2>
            </div>
            <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setTrendMode("violations")}
                className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                  trendMode === "violations"
                    ? "bg-blue-600 text-white"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Violations
              </button>
              <button
                type="button"
                onClick={() => setTrendMode("risk")}
                className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                  trendMode === "risk"
                    ? "bg-blue-600 text-white"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Risk Score
              </button>
            </div>
          </div>

          <div className="h-52">
            {data.violation_trends.length === 0 ? (
              <div className="h-full flex items-center justify-center text-xs text-slate-400">
                No call data in selected time window.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data.violation_trends} margin={{ top: 6, right: 10, left: -16, bottom: 0 }}>
                  <defs>
                    <linearGradient id="vgBlueArea" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#2563EB" stopOpacity={0.18} />
                      <stop offset="95%" stopColor="#2563EB" stopOpacity={0.0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#64748B" }} axisLine={false} tickLine={false} />
                  <YAxis tick={{ fontSize: 11, fill: "#64748B" }} axisLine={false} tickLine={false} />
                  <Tooltip
                    contentStyle={{
                      fontSize: "12px",
                      borderRadius: "8px",
                      borderColor: "#E2E8F0",
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey={trendMode === "violations" ? "violations" : "avg_risk_score"}
                    stroke="#2563EB"
                    strokeWidth={2}
                    fill="url(#vgBlueArea)"
                    dot={{ r: 3, fill: "#2563EB" }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        {/* Risk Distribution */}
        <div className="lg:col-span-3 bg-white rounded-xl border border-slate-200/80 p-5">
          <h2 className="text-[14.5px] font-semibold text-slate-900 mb-3">Risk Distribution</h2>
          <div className="flex items-center gap-3">
            <div className="relative w-36 h-44 shrink-0">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={totalDist > 0 ? pieData : [{ name: "Empty", value: 1 }]}
                    innerRadius={44}
                    outerRadius={64}
                    dataKey="value"
                    stroke="none"
                  >
                    {(totalDist > 0 ? pieData : [{ name: "Empty", value: 1 }]).map((_, i) => (
                      <Cell
                        key={i}
                        fill={totalDist > 0 ? DONUT_COLORS[i] : "#E2E8F0"}
                      />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
              <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
                <span className="text-base font-bold text-slate-900 tabular-nums">
                  {totalDist.toLocaleString()}
                </span>
                <span className="text-[10.5px] text-slate-500">Calls</span>
              </div>
            </div>

            <div className="space-y-2.5 flex-1 min-w-0 text-xs">
              {[
                { label: "Low Risk", count: data.risk_distribution.low, color: "bg-emerald-500" },
                { label: "Medium Risk", count: data.risk_distribution.medium, color: "bg-amber-500" },
                { label: "High Risk", count: data.risk_distribution.high, color: "bg-rose-500" },
              ].map((item) => {
                const pct = totalDist > 0 ? ((item.count / totalDist) * 100).toFixed(1) : "0.0";
                return (
                  <div key={item.label} className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <span className={`h-2 w-2 rounded-full shrink-0 ${item.color}`} />
                      <span className="text-slate-600 truncate">{item.label}</span>
                    </div>
                    <span className="font-semibold text-slate-900 tabular-nums">{pct}%</span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Violation Categories */}
        <div className="lg:col-span-4 bg-white rounded-xl border border-slate-200/80 p-5">
          <h2 className="text-[14.5px] font-semibold text-slate-900 mb-4">Violation Categories</h2>
          <div className="space-y-3">
            {data.violation_categories.length === 0 ? (
              <div className="text-xs text-slate-400 py-8 text-center">
                No confirmed violations in current filter.
              </div>
            ) : (
              data.violation_categories.slice(0, 5).map((cat) => (
                <div key={cat.category} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-700 font-medium truncate pr-2">{cat.category}</span>
                    <span className="text-slate-900 font-semibold tabular-nums shrink-0">
                      {cat.percentage}% ({cat.count})
                    </span>
                  </div>
                  <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-blue-600 rounded-full"
                      style={{ width: `${Math.min(100, Math.max(4, cat.percentage))}%` }}
                    />
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* Bottom Row: Recent Flagged Calls + Key Insights */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 bg-white rounded-xl border border-slate-200/80 overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
            <h2 className="text-[14.5px] font-semibold text-slate-900">Recent Analyzed Calls</h2>
            <button
              type="button"
              onClick={onViewAllCalls}
              className="text-xs font-medium text-blue-600 hover:text-blue-700 inline-flex items-center gap-1"
            >
              View Audit Logs
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-100 text-[11.5px] font-semibold text-slate-500 bg-slate-50/70">
                  <th className="py-2.5 px-4">Call ID</th>
                  <th className="py-2.5 px-3">Source</th>
                  <th className="py-2.5 px-3">Violation Type</th>
                  <th className="py-2.5 px-3">Risk Score</th>
                  <th className="py-2.5 px-3">Severity</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-4 text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-[12.5px]">
                {data.recent_flagged_calls.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="py-6 text-center text-xs text-slate-400">
                      No analyzed calls match the current filter.
                    </td>
                  </tr>
                ) : (
                  data.recent_flagged_calls.map((c) => (
                    <tr key={c.id} className="hover:bg-slate-50/70 transition-colors">
                      <td className="py-2.5 px-4 font-semibold text-slate-900 whitespace-nowrap">
                        {c.call_id}
                      </td>
                      <td className="py-2.5 px-3 whitespace-nowrap">
                        <SourceBadge source={c.data_source} />
                      </td>
                      <td className="py-2.5 px-3 text-slate-700">{c.violation_type}</td>
                      <td className="py-2.5 px-3 font-semibold text-slate-900 tabular-nums">
                        {c.risk_score.toFixed(2)}
                      </td>
                      <td className="py-2.5 px-3">
                        <SeverityBadge severity={c.severity} />
                      </td>
                      <td className="py-2.5 px-3">
                        <StatusBadge status={c.status} />
                      </td>
                      <td className="py-2.5 px-4 text-right">
                        <button
                          type="button"
                          onClick={() => onInspectCall(c.call_id)}
                          className="p-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-blue-50 hover:text-blue-700 hover:border-blue-200 transition-colors"
                          title={`Inspect ${c.call_id}`}
                        >
                          <ChevronRight className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Key Insights */}
        <div className="lg:col-span-4 bg-white rounded-xl border border-slate-200/80 p-5 space-y-3.5">
          <h2 className="text-[14.5px] font-semibold text-slate-900">Key Insights</h2>

          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200/70 flex items-start gap-3">
            <div className="p-2 rounded-lg bg-blue-50 text-blue-600 shrink-0">
              <Activity className="w-4 h-4" />
            </div>
            <div className="text-xs">
              <div className="font-semibold text-slate-800">
                {topCategory
                  ? `${topCategory.category} leads at ${topCategory.percentage}%`
                  : "Zero confirmed policy breaches"}
              </div>
              <div className="text-slate-500 mt-0.5">
                {topCategory
                  ? `${topCategory.count} confirmed incidents across audited calls`
                  : "All inspected conversations adhere to active policies"}
              </div>
            </div>
          </div>

          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200/70 flex items-start gap-3">
            <div className="p-2 rounded-lg bg-emerald-50 text-emerald-600 shrink-0">
              <CheckCircle2 className="w-4 h-4" />
            </div>
            <div className="text-xs">
              <div className="font-semibold text-slate-800">
                Compliance rate at {data.compliance_rate}%
              </div>
              <div className="text-slate-500 mt-0.5">
                {data.compliant_calls.toLocaleString()} compliant out of{" "}
                {data.total_calls.toLocaleString()} calls
              </div>
            </div>
          </div>

          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200/70 flex items-start gap-3">
            <div
              className={`p-2 rounded-lg shrink-0 ${
                withinSla ? "bg-indigo-50 text-indigo-600" : "bg-amber-50 text-amber-600"
              }`}
            >
              <Clock className="w-4 h-4" />
            </div>
            <div className="text-xs">
              <div className="font-semibold text-slate-800">
                Avg. processing time: {data.avg_processing_ms.toFixed(2)} ms
              </div>
              <div className="text-slate-500 mt-0.5">
                {withinSla
                  ? `Within SLA target (≤ ${data.sla_latency_ms} ms)`
                  : `Exceeds SLA target (≤ ${data.sla_latency_ms} ms)`}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

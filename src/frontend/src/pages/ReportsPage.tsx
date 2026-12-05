import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import type { ReportsAnalytics } from "../types";

interface ReportsPageProps {
  dataSourceFilter: string;
}

export function ReportsPage({ dataSourceFilter }: ReportsPageProps) {
  const [analytics, setAnalytics] = useState<ReportsAnalytics | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api
      .getReportsAnalytics(dataSourceFilter)
      .then(setAnalytics)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [dataSourceFilter]);

  if (loading && !analytics) {
    return <div className="p-6 text-sm text-slate-500">Generating compliance analytics...</div>;
  }

  const data = analytics;
  if (!data) {
    return <div className="p-6 text-sm text-rose-600">Unable to load compliance analytics.</div>;
  }

  return (
    <div className="space-y-5">
      {/* Header Action Bar */}
      <div className="bg-white rounded-xl border border-slate-200/80 px-5 py-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-[15px] font-semibold text-slate-900">
            Compliance &amp; Latency Performance Summary
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            All exported reports enforce mandatory PII masking (Invariant 2).
          </p>
        </div>

        <a
          href={`/api/reports/export.csv?data_source=${encodeURIComponent(dataSourceFilter)}`}
          className="px-4 py-2 rounded-lg bg-[#1D4ED8] hover:bg-blue-700 text-white text-xs font-semibold inline-flex items-center gap-2 transition-colors"
        >
          <Download className="w-3.5 h-3.5" />
          Export Masked CSV Report
        </a>
      </div>

      {/* Performance Percentiles */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-4">
        <div className="bg-white rounded-xl border border-slate-200/80 p-4">
          <div className="text-xs text-slate-500">Sample Size</div>
          <div className="text-xl font-bold text-slate-900 mt-1 tabular-nums">
            {data.performance.sample_size.toLocaleString()}
          </div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200/80 p-4">
          <div className="text-xs text-slate-500">Avg Latency</div>
          <div className="text-xl font-bold text-slate-900 mt-1 tabular-nums">
            {data.performance.avg_latency_ms} ms
          </div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200/80 p-4">
          <div className="text-xs text-slate-500">P50 Latency</div>
          <div className="text-xl font-bold text-slate-900 mt-1 tabular-nums">
            {data.performance.p50_latency_ms} ms
          </div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200/80 p-4">
          <div className="text-xs text-slate-500">P95 Latency</div>
          <div className="text-xl font-bold text-slate-900 mt-1 tabular-nums">
            {data.performance.p95_latency_ms} ms
          </div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200/80 p-4">
          <div className="text-xs text-slate-500">P99 Latency</div>
          <div className="text-xl font-bold text-slate-900 mt-1 tabular-nums">
            {data.performance.p99_latency_ms} ms
          </div>
          <div
            className={`text-[11px] font-medium mt-0.5 ${
              data.performance.within_sla ? "text-emerald-600" : "text-amber-600"
            }`}
          >
            {data.performance.within_sla
              ? `P95 within ${data.performance.sla_target_ms}ms SLA`
              : `Exceeds ${data.performance.sla_target_ms}ms SLA`}
          </div>
        </div>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white rounded-xl border border-slate-200/80 p-5">
          <h3 className="text-[14.5px] font-semibold text-slate-900 mb-4">
            Violation Distribution by Category
          </h3>
          <div className="h-64">
            {data.violation_categories.length === 0 ? (
              <div className="h-full flex items-center justify-center text-xs text-slate-400">
                No violation data available.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.violation_categories} margin={{ top: 8, right: 12, left: -12, bottom: 16 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis dataKey="category" tick={{ fontSize: 10.5, fill: "#64748B" }} interval={0} angle={-12} textAnchor="end" />
                  <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#2563EB" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200/80 p-5">
          <h3 className="text-[14.5px] font-semibold text-slate-900 mb-4">
            Average Risk Score Trend
          </h3>
          <div className="h-64">
            {data.violation_trends.length === 0 ? (
              <div className="h-full flex items-center justify-center text-xs text-slate-400">
                No trend data available.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.violation_trends} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#64748B" }} />
                  <YAxis domain={[0, 1]} tick={{ fontSize: 11, fill: "#64748B" }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="avg_risk_score" stroke="#1D4ED8" strokeWidth={2} dot={{ r: 3 }} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

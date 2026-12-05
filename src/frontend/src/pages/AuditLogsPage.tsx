import { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { api } from "../api/client";
import type { AuditLogItem } from "../types";
import { SeverityBadge, SourceBadge } from "../components/StatusBadges";

interface AuditLogsPageProps {
  globalSearch: string;
  dataSourceFilter: string;
  onInspectCall: (callId: string) => void;
}

export function AuditLogsPage({
  globalSearch,
  dataSourceFilter,
  onInspectCall,
}: AuditLogsPageProps) {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [severityFilter, setSeverityFilter] = useState("all");
  const [localSearch, setLocalSearch] = useState("");
  const [loading, setLoading] = useState(true);

  const effectiveSearch = localSearch.trim() || globalSearch.trim();

  useEffect(() => {
    setLoading(true);
    api
      .getAuditLogs({
        severity: severityFilter,
        dataSource: dataSourceFilter,
        search: effectiveSearch || undefined,
        limit: 100,
      })
      .then((res) => setLogs(res.items))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [severityFilter, dataSourceFilter, effectiveSearch]);

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl border border-slate-200/80 p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[240px] max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={localSearch}
            onChange={(e) => setLocalSearch(e.target.value)}
            placeholder="Filter audit logs by call ID, issue, or masked evidence..."
            className="w-full pl-9 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:bg-white focus:border-blue-500"
          />
        </div>

        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-500 font-medium">Severity:</span>
          {["all", "critical", "high", "medium", "low"].map((sev) => (
            <button
              key={sev}
              type="button"
              onClick={() => setSeverityFilter(sev)}
              className={`px-2.5 py-1 rounded-md font-medium capitalize border transition-colors ${
                severityFilter === sev
                  ? "bg-[#1C2D4F] text-white border-[#1C2D4F]"
                  : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
              }`}
            >
              {sev}
            </button>
          ))}
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200/80 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 border-b border-slate-100">
              <tr>
                <th className="py-2.5 px-4">Call ID</th>
                <th className="py-2.5 px-3">Timestamp</th>
                <th className="py-2.5 px-3">Source</th>
                <th className="py-2.5 px-3">Detected Issue</th>
                <th className="py-2.5 px-3">Severity</th>
                <th className="py-2.5 px-3">Risk</th>
                <th className="py-2.5 px-3">Supporting Evidence (Masked)</th>
                <th className="py-2.5 px-4">Action Taken</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-slate-400">
                    Loading audit records...
                  </td>
                </tr>
              ) : logs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-slate-400">
                    No audit records match the current filter.
                  </td>
                </tr>
              ) : (
                logs.map((row) => (
                  <tr
                    key={row.id}
                    onClick={() => onInspectCall(row.call_id)}
                    className="hover:bg-slate-50 cursor-pointer"
                  >
                    <td className="py-2.5 px-4 font-semibold text-blue-700 whitespace-nowrap">
                      {row.call_id}
                    </td>
                    <td className="py-2.5 px-3 text-slate-500 whitespace-nowrap">
                      {new Date(row.timestamp).toLocaleString()}
                    </td>
                    <td className="py-2.5 px-3">
                      <SourceBadge source={row.data_source} />
                    </td>
                    <td className="py-2.5 px-3 font-medium text-slate-800 whitespace-nowrap">
                      {row.primary_issue}
                    </td>
                    <td className="py-2.5 px-3">
                      <SeverityBadge severity={row.severity} />
                    </td>
                    <td className="py-2.5 px-3 font-semibold tabular-nums">
                      {row.risk_score.toFixed(2)}
                    </td>
                    <td className="py-2.5 px-3 max-w-xs truncate font-mono text-[11px] text-slate-600">
                      {row.supporting_evidence}
                    </td>
                    <td className="py-2.5 px-4 max-w-xs truncate text-slate-600">
                      {row.action_taken}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

import { useState } from "react";
import { Bell, Calendar, Check, Database, Search } from "lucide-react";
import type { AlertItem, NavPage } from "../types";

interface TopBarProps {
  activePage: NavPage;
  searchQuery: string;
  onSearchChange: (value: string) => void;
  daysFilter: number;
  onDaysChange: (days: number) => void;
  dataSourceFilter: string;
  onDataSourceChange: (src: string) => void;
  alerts: AlertItem[];
  onAcknowledgeAlert: (id: number) => void;
}

const PAGE_META: Record<NavPage, { title: string; subtitle: string }> = {
  overview: {
    title: "Overview",
    subtitle: "Monitor voice agent safety, policy compliance and system health",
  },
  conversations: {
    title: "Conversation Analysis",
    subtitle: "Inspect individual transcripts, PII redactions, policy evidence, and risk scoring",
  },
  batch: {
    title: "Batch Analysis",
    subtitle: "Process CSV/JSON call batches and simulate 100,000-call synthetic workloads",
  },
  policies: {
    title: "Policies & Invariants",
    subtitle: "Manage safety policies and verify non-negotiable system invariants",
  },
  reports: {
    title: "Reports & Analytics",
    subtitle: "Compliance analytics, latency percentiles, and masked CSV reporting",
  },
  audit: {
    title: "Audit Logs",
    subtitle: "Immutable, idempotent safety audit trail and critical compliance alerts",
  },
  settings: {
    title: "Settings",
    subtitle: "Configure SLA budgets, risk thresholds, and export masking behavior",
  },
};

export function TopBar({
  activePage,
  searchQuery,
  onSearchChange,
  daysFilter,
  onDaysChange,
  dataSourceFilter,
  onDataSourceChange,
  alerts,
  onAcknowledgeAlert,
}: TopBarProps) {
  const [alertsOpen, setAlertsOpen] = useState(false);
  const meta = PAGE_META[activePage];
  const unacked = alerts.filter((a) => !a.acknowledged);

  return (
    <header className="bg-white border-b border-slate-200/80 px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
      <div>
        <h1 className="text-[20px] font-semibold text-slate-900 leading-tight">{meta.title}</h1>
        <p className="text-[12.5px] text-slate-500 mt-0.5">{meta.subtitle}</p>
      </div>

      <div className="flex items-center gap-2.5 flex-wrap">
        {/* Global Search */}
        <div className="relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search call ID, policy or keyword..."
            className="w-60 sm:w-64 pl-9 pr-3 py-1.5 text-[13px] bg-slate-50 border border-slate-200 rounded-lg text-slate-800 placeholder:text-slate-400 focus:outline-none focus:bg-white focus:border-blue-500 transition-colors"
          />
        </div>

        {/* Data Source Filter (distinguishes synthetic vs production/uploaded) */}
        <div className="relative flex items-center">
          <Database className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 pointer-events-none" />
          <select
            aria-label="Data Source Filter"
            value={dataSourceFilter}
            onChange={(e) => onDataSourceChange(e.target.value)}
            className="pl-8 pr-3 py-1.5 text-[12.5px] font-medium bg-white border border-slate-200 rounded-lg text-slate-700 focus:outline-none focus:border-blue-500"
          >
            <option value="all">All Traffic</option>
            <option value="synthetic">Synthetic Sim</option>
            <option value="production">Production Calls</option>
            <option value="uploaded">Uploaded Batches</option>
          </select>
        </div>

        {/* Time Range Filter */}
        <div className="relative flex items-center">
          <Calendar className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 pointer-events-none" />
          <select
            aria-label="Time Window Filter"
            value={daysFilter}
            onChange={(e) => onDaysChange(Number(e.target.value))}
            className="pl-8 pr-3 py-1.5 text-[12.5px] font-medium bg-white border border-slate-200 rounded-lg text-slate-700 focus:outline-none focus:border-blue-500"
          >
            <option value={7}>Last 7 Days</option>
            <option value={30}>Last 30 Days</option>
            <option value={0}>All Time</option>
          </select>
        </div>

        {/* Alerts Bell */}
        <div className="relative">
          <button
            type="button"
            onClick={() => setAlertsOpen((v) => !v)}
            className="relative p-2 rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 transition-colors"
            title="High-severity compliance alerts"
          >
            <Bell className="w-4 h-4" />
            {unacked.length > 0 && (
              <span className="absolute -top-1 -right-1 min-w-[17px] h-[17px] px-1 rounded-full bg-rose-600 text-white text-[10px] font-semibold flex items-center justify-center">
                {unacked.length > 9 ? "9+" : unacked.length}
              </span>
            )}
          </button>

          {alertsOpen && (
            <div className="absolute right-0 mt-2 w-80 bg-white border border-slate-200 rounded-xl shadow-lg z-40 overflow-hidden">
              <div className="px-4 py-2.5 border-b border-slate-100 flex items-center justify-between bg-slate-50">
                <span className="text-xs font-semibold text-slate-800">
                  Compliance Alerts ({unacked.length} unread)
                </span>
                <button
                  type="button"
                  onClick={() => setAlertsOpen(false)}
                  className="text-xs text-slate-500 hover:text-slate-700"
                >
                  Close
                </button>
              </div>
              <div className="max-h-72 overflow-y-auto divide-y divide-slate-100">
                {alerts.length === 0 ? (
                  <div className="p-4 text-xs text-slate-500 text-center">
                    No alerts recorded yet.
                  </div>
                ) : (
                  alerts.slice(0, 8).map((al) => (
                    <div key={al.id} className="p-3 text-xs flex items-start justify-between gap-2">
                      <div>
                        <div className="font-semibold text-slate-800">{al.call_id}</div>
                        <div className="text-slate-600 mt-0.5">{al.message}</div>
                      </div>
                      {!al.acknowledged && (
                        <button
                          type="button"
                          onClick={() => onAcknowledgeAlert(al.id)}
                          className="shrink-0 p-1 rounded bg-slate-100 hover:bg-emerald-50 text-slate-600 hover:text-emerald-700"
                          title="Acknowledge alert"
                        >
                          <Check className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
        </div>

        {/* User Avatar */}
        <div
          className="h-8 w-8 rounded-full bg-[#1C2D4F] text-white text-xs font-semibold flex items-center justify-center border border-slate-300"
          title="VoiceGuard Safety Reviewer"
        >
          NK
        </div>
      </div>
    </header>
  );
}

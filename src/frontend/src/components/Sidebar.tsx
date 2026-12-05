import {
  BarChart3,
  FileText,
  Headphones,
  Home,
  Layers,
  Settings,
  ShieldCheck,
} from "lucide-react";
import type { HealthStatus, NavPage } from "../types";

interface SidebarProps {
  activePage: NavPage;
  onSelectPage: (page: NavPage) => void;
  health: HealthStatus | null;
}

const NAV_ITEMS: Array<{ id: NavPage; label: string; icon: typeof Home }> = [
  { id: "overview", label: "Overview", icon: Home },
  { id: "conversations", label: "Conversations", icon: Headphones },
  { id: "batch", label: "Batch Analysis", icon: Layers },
  { id: "policies", label: "Policies & Invariants", icon: ShieldCheck },
  { id: "reports", label: "Reports", icon: BarChart3 },
  { id: "audit", label: "Audit Logs", icon: FileText },
  { id: "settings", label: "Settings", icon: Settings },
];

export function Sidebar({ activePage, onSelectPage, health }: SidebarProps) {
  const isHealthy = !health || health.status === "healthy";
  const callsPerMin = health?.estimated_calls_per_min ?? 0;

  return (
    <aside className="w-64 shrink-0 bg-[#0E172A] text-slate-200 flex flex-col justify-between min-h-screen border-r border-slate-800/80">
      <div>
        {/* Brand Header */}
        <div className="px-5 py-5 border-b border-slate-800/70 flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-[#1B2A4A] border border-blue-400/25 flex items-center justify-center shrink-0">
            {/* Waveform-inspired VoiceGuard emblem */}
            <svg viewBox="0 0 28 24" className="w-5 h-5 text-blue-400" fill="none">
              <rect x="2" y="9" width="2.4" height="6" rx="1.2" fill="currentColor" opacity="0.7" />
              <rect x="6.5" y="5" width="2.4" height="14" rx="1.2" fill="currentColor" opacity="0.9" />
              <rect x="11" y="2" width="2.6" height="20" rx="1.3" fill="#60A5FA" />
              <rect x="15.7" y="6" width="2.4" height="12" rx="1.2" fill="currentColor" opacity="0.9" />
              <rect x="20.2" y="8" width="2.4" height="8" rx="1.2" fill="currentColor" opacity="0.7" />
              <rect x="24.5" y="10.5" width="2" height="3" rx="1" fill="currentColor" opacity="0.5" />
            </svg>
          </div>
          <div className="min-w-0">
            <div className="text-[15px] font-semibold tracking-tight text-white leading-tight">
              VoiceGuard AI
            </div>
            <div className="text-[11px] text-slate-400 truncate mt-0.5">
              Voice Agent Safety &amp; Compliance
            </div>
          </div>
        </div>

        {/* Navigation Links */}
        <nav className="px-3 py-4 space-y-1" aria-label="Primary Navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectPage(item.id)}
                className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-[13.5px] font-medium transition-colors text-left ${
                  active
                    ? "bg-[#1C2D4F] text-white border border-blue-500/30"
                    : "text-slate-300 hover:bg-slate-800/60 hover:text-white border border-transparent"
                }`}
              >
                <Icon
                  className={`w-[17px] h-[17px] shrink-0 ${
                    active ? "text-blue-400" : "text-slate-400"
                  }`}
                />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      {/* Bottom System Health Card */}
      <div className="p-3.5">
        <div className="rounded-xl bg-[#142038] border border-slate-700/60 p-3.5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span
                className={`h-2 w-2 rounded-full ${
                  isHealthy ? "bg-emerald-400" : "bg-amber-400"
                }`}
              />
              <span className="text-xs font-semibold text-white">
                {isHealthy ? "System Healthy" : "Degraded"}
              </span>
            </div>
            <div className="flex items-end gap-0.5 h-3.5">
              <span className="w-1 h-1.5 bg-blue-400/60 rounded-sm" />
              <span className="w-1 h-2.5 bg-blue-400/80 rounded-sm" />
              <span className="w-1 h-3.5 bg-blue-400 rounded-sm" />
            </div>
          </div>
          <p className="text-[11px] text-slate-400 mt-1">
            Processing normally · {health?.avg_latency_ms ?? 0} ms avg
          </p>

          <div className="mt-3 pt-2.5 border-t border-slate-700/50 grid grid-cols-2 gap-2">
            <div>
              <div className="text-sm font-semibold text-white tabular-nums">
                {callsPerMin > 0 ? callsPerMin.toLocaleString() : "—"}
              </div>
              <div className="text-[10px] text-slate-400">Est. Calls/min</div>
            </div>
            <div>
              <div className="text-sm font-semibold text-white tabular-nums">
                {health?.uptime_percentage ?? 99.9}%
              </div>
              <div className="text-[10px] text-slate-400">Uptime</div>
            </div>
          </div>
        </div>
      </div>
    </aside>
  );
}

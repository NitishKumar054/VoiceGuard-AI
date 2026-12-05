import { useEffect, useState } from "react";
import { CheckCircle2, Save } from "lucide-react";
import { api } from "../api/client";
import type { HealthStatus, RuntimeSettings } from "../types";

export function SettingsPage({ health }: { health: HealthStatus | null }) {
  const [form, setForm] = useState<RuntimeSettings | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);

  useEffect(() => {
    api.getSettings().then(setForm).catch(() => {});
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form) return;
    setSaving(true);
    setSavedNotice(false);
    try {
      const updated = await api.updateSettings(form);
      setForm(updated);
      setSavedNotice(true);
    } finally {
      setSaving(false);
    }
  };

  if (!form) {
    return <div className="p-6 text-sm text-slate-500">Loading settings...</div>;
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <form
        onSubmit={handleSave}
        className="lg:col-span-7 bg-white rounded-xl border border-slate-200/80 p-5 space-y-4"
      >
        <div>
          <h2 className="text-[15px] font-semibold text-slate-900">
            Risk Thresholds &amp; SLA Configuration
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Active policy epoch: <span className="font-mono">{form.policy_version}</span>
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
          <div>
            <label className="block font-medium text-slate-700 mb-1">
              SLA Latency Target (ms)
            </label>
            <input
              type="number"
              step="10"
              min="10"
              max="10000"
              value={form.sla_latency_ms}
              onChange={(e) => setForm({ ...form, sla_latency_ms: Number(e.target.value) })}
              className="w-full px-3 py-2 border border-slate-200 rounded-lg"
            />
          </div>

          <div>
            <label className="block font-medium text-slate-700 mb-1">
              Confirmed Confidence Threshold
            </label>
            <input
              type="number"
              step="0.05"
              min="0.50"
              max="0.99"
              value={form.confirmed_confidence_threshold}
              onChange={(e) =>
                setForm({ ...form, confirmed_confidence_threshold: Number(e.target.value) })
              }
              className="w-full px-3 py-2 border border-slate-200 rounded-lg"
            />
          </div>

          <div>
            <label className="block font-medium text-slate-700 mb-1">
              Medium Risk Threshold
            </label>
            <input
              type="number"
              step="0.05"
              min="0.05"
              max="0.90"
              value={form.medium_risk_threshold}
              onChange={(e) =>
                setForm({ ...form, medium_risk_threshold: Number(e.target.value) })
              }
              className="w-full px-3 py-2 border border-slate-200 rounded-lg"
            />
          </div>

          <div>
            <label className="block font-medium text-slate-700 mb-1">
              High Risk Threshold
            </label>
            <input
              type="number"
              step="0.05"
              min="0.10"
              max="0.98"
              value={form.high_risk_threshold}
              onChange={(e) =>
                setForm({ ...form, high_risk_threshold: Number(e.target.value) })
              }
              className="w-full px-3 py-2 border border-slate-200 rounded-lg"
            />
          </div>
        </div>

        <div className="pt-2 space-y-2 text-xs text-slate-700">
          <div className="flex items-center justify-between p-3 rounded-lg bg-slate-50 border border-slate-200/70">
            <div>
              <div className="font-semibold text-slate-800">Mandatory Export Masking (Invariant 2)</div>
              <div className="text-slate-500">Sensitive PII is always masked in CSV exports</div>
            </div>
            <span className="px-2.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
              Locked ON
            </span>
          </div>
        </div>

        {savedNotice && (
          <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4" />
            Settings saved successfully.
          </div>
        )}

        <button
          type="submit"
          disabled={saving}
          className="px-4 py-2 rounded-lg bg-[#1D4ED8] hover:bg-blue-700 text-white text-xs font-semibold inline-flex items-center gap-2"
        >
          <Save className="w-3.5 h-3.5" />
          {saving ? "Saving..." : "Save Configuration"}
        </button>
      </form>

      <div className="lg:col-span-5 bg-white rounded-xl border border-slate-200/80 p-5 space-y-3 text-xs">
        <h2 className="text-[15px] font-semibold text-slate-900">Runtime Engine Telemetry</h2>
        <div className="divide-y divide-slate-100">
          <div className="py-2.5 flex justify-between">
            <span className="text-slate-500">Service Version</span>
            <span className="font-semibold text-slate-900">{health?.version ?? "1.0.0"}</span>
          </div>
          <div className="py-2.5 flex justify-between">
            <span className="text-slate-500">Database Backend</span>
            <span className="font-semibold text-slate-900">SQLite (WAL Mode)</span>
          </div>
          <div className="py-2.5 flex justify-between">
            <span className="text-slate-500">Stored Call Records</span>
            <span className="font-semibold text-slate-900 tabular-nums">
              {health?.total_calls_stored?.toLocaleString() ?? 0}
            </span>
          </div>
          <div className="py-2.5 flex justify-between">
            <span className="text-slate-500">Active Safety Policies</span>
            <span className="font-semibold text-slate-900">{health?.active_policies ?? 0}</span>
          </div>
          <div className="py-2.5 flex justify-between">
            <span className="text-slate-500">Avg Engine Latency</span>
            <span className="font-semibold text-slate-900">{health?.avg_latency_ms ?? 0} ms</span>
          </div>
        </div>
      </div>
    </div>
  );
}

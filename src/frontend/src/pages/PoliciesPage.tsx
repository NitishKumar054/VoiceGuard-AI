import { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Lock, Play, Plus, ShieldCheck, XCircle } from "lucide-react";
import { api } from "../api/client";
import type { InvariantItem, PolicyRule } from "../types";
import { SeverityBadge } from "../components/StatusBadges";

export function PoliciesPage() {
  const [policies, setPolicies] = useState<PolicyRule[]>([]);
  const [invariants, setInvariants] = useState<InvariantItem[]>([]);
  const [lastRunId, setLastRunId] = useState<string | null>(null);
  const [verifying, setVerifying] = useState(false);
  const [policyError, setPolicyError] = useState<string | null>(null);
  const [showAdd, setShowAdd] = useState(false);

  const [newCode, setNewCode] = useState("POL-CUS-007");
  const [newName, setNewName] = useState("");
  const [newCategory, setNewCategory] = useState("Misleading Information");
  const [newDesc, setNewDesc] = useState("");
  const [newKeywords, setNewKeywords] = useState("");
  const [newAction, setNewAction] = useState("Flag for compliance audit");

  const loadAll = () => {
    api.getPolicies().then((r) => setPolicies(r.policies)).catch(() => {});
    api
      .getInvariants()
      .then((r) => {
        setInvariants(r.invariants);
        setLastRunId(r.last_run_id);
      })
      .catch(() => {});
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleTogglePolicy = async (pol: PolicyRule) => {
    setPolicyError(null);
    try {
      await api.updatePolicy(pol.policy_code, { enabled: !pol.enabled });
      loadAll();
    } catch (err) {
      // Surfacing Invariant 8 protection cleanly
      setPolicyError(err instanceof Error ? err.message : "Failed to update policy");
    }
  };

  const handleVerifyInvariants = async () => {
    setVerifying(true);
    try {
      const res = await api.verifyInvariants();
      setInvariants(res.invariants);
      setLastRunId(res.run_id);
    } finally {
      setVerifying(false);
    }
  };

  const handleCreatePolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    setPolicyError(null);
    try {
      await api.createPolicy({
        policy_code: newCode,
        name: newName,
        category: newCategory,
        description: newDesc,
        severity: "medium",
        weight: 0.65,
        keywords: newKeywords.split(",").map((s) => s.trim()).filter(Boolean),
        recommended_action: newAction,
      });
      setShowAdd(false);
      setNewName("");
      setNewDesc("");
      setNewKeywords("");
      loadAll();
    } catch (err) {
      setPolicyError(err instanceof Error ? err.message : "Failed to create policy");
    }
  };

  const passedCount = invariants.filter((i) => i.passed === true).length;

  return (
    <div className="space-y-5">
      {/* Policy Management */}
      <div className="bg-white rounded-xl border border-slate-200/80 overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[15px] font-semibold text-slate-900">Safety Policy Registry</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Mandatory core policies are locked by Invariant 8 and cannot be disabled.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowAdd((v) => !v)}
            className="px-3 py-1.5 rounded-lg bg-[#1D4ED8] hover:bg-blue-700 text-white text-xs font-semibold inline-flex items-center gap-1.5"
          >
            <Plus className="w-3.5 h-3.5" />
            Add Configurable Policy
          </button>
        </div>

        {policyError && (
          <div className="mx-5 mt-4 p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-amber-700 shrink-0" />
            <span>{policyError}</span>
          </div>
        )}

        {showAdd && (
          <form onSubmit={handleCreatePolicy} className="p-5 bg-slate-50 border-b border-slate-200 grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <input
              required
              placeholder="Policy Code (e.g. POL-CUS-007)"
              value={newCode}
              onChange={(e) => setNewCode(e.target.value)}
              className="px-3 py-2 bg-white border border-slate-200 rounded-lg"
            />
            <input
              required
              placeholder="Policy Name"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="px-3 py-2 bg-white border border-slate-200 rounded-lg"
            />
            <select
              aria-label="Policy Category"
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value)}
              className="px-3 py-2 bg-white border border-slate-200 rounded-lg md:col-span-2"
            >
              <option value="Misleading Information">Misleading Information</option>
              <option value="Unauthorized Financial Promises">Unauthorized Financial Promises</option>
              <option value="Confidential Information Disclosure">Confidential Information Disclosure</option>
              <option value="Policy Bypass Attempts">Policy Bypass Attempts</option>
              <option value="PII Disclosure">PII Disclosure</option>
            </select>
            <input
              required
              placeholder="Description"
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
              className="px-3 py-2 bg-white border border-slate-200 rounded-lg md:col-span-2"
            />
            <input
              required
              placeholder="Comma-separated trigger phrases"
              value={newKeywords}
              onChange={(e) => setNewKeywords(e.target.value)}
              className="px-3 py-2 bg-white border border-slate-200 rounded-lg"
            />
            <input
              required
              placeholder="Recommended Action"
              value={newAction}
              onChange={(e) => setNewAction(e.target.value)}
              className="px-3 py-2 bg-white border border-slate-200 rounded-lg"
            />
            <div className="md:col-span-2 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowAdd(false)}
                className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-slate-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-4 py-1.5 rounded-lg bg-slate-900 text-white font-semibold"
              >
                Save Policy
              </button>
            </div>
          </form>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 border-b border-slate-100">
              <tr>
                <th className="py-2.5 px-4">Code</th>
                <th className="py-2.5 px-3">Policy &amp; Description</th>
                <th className="py-2.5 px-3">Category</th>
                <th className="py-2.5 px-3">Severity</th>
                <th className="py-2.5 px-3">Weight</th>
                <th className="py-2.5 px-4 text-right">State</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {policies.map((pol) => (
                <tr key={pol.policy_code} className="hover:bg-slate-50/70">
                  <td className="py-3 px-4 font-mono font-semibold text-slate-800 whitespace-nowrap">
                    {pol.policy_code}
                  </td>
                  <td className="py-3 px-3">
                    <div className="font-semibold text-slate-900 flex items-center gap-1.5">
                      {pol.name}
                      {pol.is_mandatory && (
                        <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 text-[10px] font-medium">
                          <Lock className="w-2.5 h-2.5" /> Mandatory
                        </span>
                      )}
                    </div>
                    <div className="text-slate-500 mt-0.5">{pol.description}</div>
                  </td>
                  <td className="py-3 px-3 text-slate-700 whitespace-nowrap">{pol.category}</td>
                  <td className="py-3 px-3">
                    <SeverityBadge severity={pol.severity} />
                  </td>
                  <td className="py-3 px-3 font-semibold tabular-nums">{pol.weight.toFixed(2)}</td>
                  <td className="py-3 px-4 text-right">
                    <button
                      type="button"
                      onClick={() => handleTogglePolicy(pol)}
                      className={`px-3 py-1 rounded-md text-[11px] font-semibold border transition-colors ${
                        pol.enabled
                          ? "bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100"
                          : "bg-slate-100 text-slate-600 border-slate-200 hover:bg-slate-200"
                      }`}
                      title={
                        pol.is_mandatory
                          ? "Mandatory rule (attempting disable tests Invariant 8 protection)"
                          : "Toggle configurable policy"
                      }
                    >
                      {pol.enabled ? "Enabled" : "Disabled"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Live Invariant Verification Suite */}
      <div className="bg-white rounded-xl border border-slate-200/80 overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <ShieldCheck className="w-5 h-5 text-blue-600" />
            <div>
              <h2 className="text-[15px] font-semibold text-slate-900">
                Non-Negotiable System Invariants (10/10)
              </h2>
              <p className="text-xs text-slate-500">
                {lastRunId
                  ? `Latest verification run: ${lastRunId} (${passedCount}/${invariants.length} passed)`
                  : "Execute live empirical verification suite against isolated SQLite WAL database"}
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={verifying}
            onClick={handleVerifyInvariants}
            className="px-4 py-2 rounded-lg bg-[#1C2D4F] hover:bg-slate-800 disabled:opacity-60 text-white text-xs font-semibold inline-flex items-center gap-2"
          >
            <Play className="w-3.5 h-3.5" />
            {verifying ? "Verifying All 10 Invariants..." : "Run Invariant Verification Suite"}
          </button>
        </div>

        <div className="divide-y divide-slate-100">
          {invariants.map((inv) => (
            <div key={inv.invariant_id} className="p-4 flex flex-col sm:flex-row sm:items-start justify-between gap-3">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-bold text-slate-700 bg-slate-100 px-2 py-0.5 rounded">
                    {inv.invariant_id}
                  </span>
                  <span className="text-[13px] font-semibold text-slate-900">{inv.invariant_name}</span>
                </div>
                <div className="text-xs text-slate-600">
                  <strong>Verification Evidence:</strong> <span className="font-mono">{inv.details}</span>
                </div>
                <div className="text-[11px] text-slate-500">
                  <strong>Assumption:</strong> {inv.assumption} &middot; <strong>Limitation:</strong>{" "}
                  {inv.limitation}
                </div>
              </div>

              <div className="shrink-0">
                {inv.passed === true ? (
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200 text-xs font-semibold">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Verified Pass
                  </span>
                ) : inv.passed === false ? (
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-rose-50 text-rose-700 border border-rose-200 text-xs font-semibold">
                    <XCircle className="w-3.5 h-3.5" /> Failed
                  </span>
                ) : (
                  <span className="inline-flex items-center px-2.5 py-1 rounded-md bg-slate-100 text-slate-600 text-xs font-medium">
                    Pending Run
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

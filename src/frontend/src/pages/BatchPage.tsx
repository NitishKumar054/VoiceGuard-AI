import { useEffect, useState } from "react";
import { AlertTriangle, Cpu, Download, FileSpreadsheet, Play, Upload } from "lucide-react";
import { api } from "../api/client";
import type { BatchJob } from "../types";
import { SourceBadge, StatusBadge } from "../components/StatusBadges";

interface BatchPageProps {
  onBatchComplete: () => void;
}

export function BatchPage({ onBatchComplete }: BatchPageProps) {
  const [jobs, setJobs] = useState<BatchJob[]>([]);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewRows, setPreviewRows] = useState<Array<Record<string, string>>>([]);
  const [activeJob, setActiveJob] = useState<BatchJob | null>(null);
  const [uploading, setUploading] = useState(false);
  const [simulating, setSimulating] = useState(false);
  const [simCount, setSimCount] = useState<number>(1000);
  const [error, setError] = useState<string | null>(null);

  const loadJobs = () => {
    api.getBatchJobs().then((res) => setJobs(res.jobs)).catch(() => {});
  };

  useEffect(() => {
    loadJobs();
  }, []);

  const handleFileChange = async (file: File | null) => {
    setSelectedFile(file);
    setPreviewRows([]);
    setError(null);
    if (!file) return;
    try {
      const text = await file.slice(0, 65536).text();
      if (file.name.toLowerCase().endsWith(".json")) {
        const parsed = JSON.parse(text);
        const arr = Array.isArray(parsed) ? parsed : Array.isArray(parsed?.calls) ? parsed.calls : [parsed];
        setPreviewRows(
          arr.slice(0, 5).map((r: Record<string, unknown>, i: number) => ({
            row: String(i + 1),
            call_id: String(r?.call_id ?? "—"),
            agent_id: String(r?.agent_id ?? "—"),
            transcript: String(r?.transcript ?? "").slice(0, 90),
          }))
        );
      } else {
        const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0);
        setPreviewRows(
          lines.slice(1, 6).map((line, i) => ({
            row: String(i + 1),
            raw: line.slice(0, 120),
          }))
        );
      }
    } catch {
      setPreviewRows([{ row: "1", note: "Preview unavailable (backend will isolate malformed rows)" }]);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) return;
    setUploading(true);
    setError(null);
    try {
      const job = await api.uploadBatch(selectedFile);
      setActiveJob(job);
      loadJobs();
      onBatchComplete();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const handleSimulate = async () => {
    setSimulating(true);
    setError(null);
    try {
      const job = await api.simulateSynthetic({
        count: simCount,
        seed: 42,
        persist_to_db: simCount <= 5000,
      });
      setActiveJob(job);
      loadJobs();
      onBatchComplete();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation failed");
    } finally {
      setSimulating(false);
    }
  };

  const inspectJob = async (batchId: string) => {
    try {
      const full = await api.getBatchJob(batchId);
      setActiveJob(full);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load batch");
    }
  };

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Upload CSV/JSON */}
        <div className="lg:col-span-6 bg-white rounded-xl border border-slate-200/80 p-5 space-y-4">
          <div className="flex items-center gap-2">
            <Upload className="w-4 h-4 text-blue-600" />
            <h2 className="text-[14.5px] font-semibold text-slate-900">CSV / JSON Batch Upload</h2>
          </div>

          <label className="block border-2 border-dashed border-slate-200 hover:border-blue-400 rounded-xl p-5 text-center cursor-pointer transition-colors bg-slate-50/50">
            <input
              type="file"
              accept=".csv,.json"
              className="hidden"
              onChange={(e) => handleFileChange(e.target.files?.[0] ?? null)}
            />
            <FileSpreadsheet className="w-7 h-7 text-slate-400 mx-auto mb-2" />
            <div className="text-xs font-semibold text-slate-700">
              {selectedFile ? selectedFile.name : "Click to select CSV or JSON transcript file"}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              Expected columns/keys: call_id, transcript (optional: agent_id, channel, timestamp)
            </div>
          </label>

          {previewRows.length > 0 && (
            <div className="rounded-lg border border-slate-200 overflow-hidden">
              <div className="px-3 py-1.5 bg-slate-50 border-b border-slate-200 text-[11px] font-semibold text-slate-600">
                Dataset Preview (first {previewRows.length} rows)
              </div>
              <div className="divide-y divide-slate-100 text-[11.5px] max-h-36 overflow-y-auto">
                {previewRows.map((row, idx) => (
                  <div key={idx} className="px-3 py-1.5 font-mono text-slate-700 truncate">
                    {JSON.stringify(row)}
                  </div>
                ))}
              </div>
            </div>
          )}

          <button
            type="button"
            disabled={!selectedFile || uploading}
            onClick={handleUpload}
            className="w-full py-2 px-4 rounded-lg bg-[#1D4ED8] hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold inline-flex items-center justify-center gap-2"
          >
            <Play className="w-3.5 h-3.5" />
            {uploading ? "Processing Batch..." : "Process Uploaded Batch"}
          </button>
        </div>

        {/* Synthetic 100k Scale Simulator */}
        <div className="lg:col-span-6 bg-white rounded-xl border border-slate-200/80 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Cpu className="w-4 h-4 text-indigo-600" />
              <h2 className="text-[14.5px] font-semibold text-slate-900">
                Synthetic Workload Simulator (Up to 100k Calls)
              </h2>
            </div>
            <span className="text-[11px] px-2 py-0.5 rounded bg-slate-100 text-slate-600 font-medium">
              Tagged Synthetic
            </span>
          </div>

          <p className="text-xs text-slate-600 leading-relaxed">
            Runs the real deterministic Safety Engine over reproducible synthetic voice-agent transcripts.
            Runs up to 5,000 calls persist every row to SQLite; larger runs (up to 100,000) execute full
            streaming audit &amp; measure actual wall time, throughput, and P50/P95/P99 latencies.
          </p>

          <div>
            <label className="block text-[11.5px] font-medium text-slate-600 mb-1.5">
              Synthetic Call Volume
            </label>
            <div className="grid grid-cols-4 gap-2">
              {[500, 1000, 10000, 100000].map((n) => (
                <button
                  key={n}
                  type="button"
                  onClick={() => setSimCount(n)}
                  className={`py-2 rounded-lg text-xs font-semibold border transition-colors ${
                    simCount === n
                      ? "bg-[#1C2D4F] text-white border-[#1C2D4F]"
                      : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  {n.toLocaleString()}
                </button>
              ))}
            </div>
          </div>

          <button
            type="button"
            disabled={simulating}
            onClick={handleSimulate}
            className="w-full py-2 px-4 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white text-xs font-semibold inline-flex items-center justify-center gap-2"
          >
            <Play className="w-3.5 h-3.5" />
            {simulating
              ? `Simulating ${simCount.toLocaleString()} Calls...`
              : `Run ${simCount.toLocaleString()}-Call Synthetic Workload`}
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
          {error}
        </div>
      )}

      {/* Active Batch Result Details */}
      {activeJob && (
        <div className="bg-white rounded-xl border border-slate-200/80 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2.5">
                <h3 className="text-sm font-bold text-slate-900">{activeJob.batch_id}</h3>
                <StatusBadge status={activeJob.status} />
                <SourceBadge source={activeJob.data_source} />
              </div>
              <div className="text-xs text-slate-500 mt-0.5">
                {activeJob.filename} &middot; Duration: {activeJob.duration_ms.toFixed(1)} ms
                {activeJob.throughput_calls_per_sec
                  ? ` · ${activeJob.throughput_calls_per_sec.toLocaleString()} calls/sec`
                  : ""}
              </div>
            </div>

            {activeJob.succeeded_records > 0 && activeJob.total_records <= 5000 && (
              <a
                href={`/api/batch/jobs/${encodeURIComponent(activeJob.batch_id)}/export`}
                className="px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 inline-flex items-center gap-1.5"
              >
                <Download className="w-3.5 h-3.5" />
                Download Masked CSV
              </a>
            )}
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200/70">
              <div className="text-slate-500">Total Records</div>
              <div className="text-base font-bold text-slate-900 mt-0.5 tabular-nums">
                {activeJob.total_records.toLocaleString()}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-emerald-50/50 border border-emerald-200/70">
              <div className="text-emerald-700">Succeeded</div>
              <div className="text-base font-bold text-emerald-900 mt-0.5 tabular-nums">
                {activeJob.succeeded_records.toLocaleString()}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-rose-50/50 border border-rose-200/70">
              <div className="text-rose-700">Failed</div>
              <div className="text-base font-bold text-rose-900 mt-0.5 tabular-nums">
                {activeJob.failed_records.toLocaleString()}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-amber-50/50 border border-amber-200/70">
              <div className="text-amber-700">Flagged</div>
              <div className="text-base font-bold text-amber-900 mt-0.5 tabular-nums">
                {activeJob.flagged_records.toLocaleString()}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200/70">
              <div className="text-slate-500">Avg Risk</div>
              <div className="text-base font-bold text-slate-900 mt-0.5 tabular-nums">
                {activeJob.avg_risk_score.toFixed(3)}
              </div>
            </div>
          </div>

          {activeJob.p95_latency_ms !== undefined && (
            <div className="text-xs text-slate-600 bg-slate-50 border border-slate-200/70 rounded-lg px-3.5 py-2 flex flex-wrap gap-4">
              <span><strong>P50:</strong> {activeJob.p50_latency_ms} ms</span>
              <span><strong>P95:</strong> {activeJob.p95_latency_ms} ms</span>
              <span><strong>P99:</strong> {activeJob.p99_latency_ms} ms</span>
              <span><strong>RSS Memory:</strong> {activeJob.memory_rss_mb} MB</span>
            </div>
          )}

          {activeJob.failures && activeJob.failures.length > 0 && (
            <div className="border border-rose-200 rounded-lg overflow-hidden">
              <div className="px-3.5 py-2 bg-rose-50 border-b border-rose-200 text-xs font-semibold text-rose-800 flex items-center gap-2">
                <AlertTriangle className="w-3.5 h-3.5" />
                Isolated Failed Records ({activeJob.failures.length})
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                    <tr>
                      <th className="py-2 px-3">Row</th>
                      <th className="py-2 px-3">Call ID</th>
                      <th className="py-2 px-3">Error</th>
                      <th className="py-2 px-3">Masked Preview</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {activeJob.failures.map((f, i) => (
                      <tr key={i}>
                        <td className="py-2 px-3 font-mono">{f.row_index}</td>
                        <td className="py-2 px-3">{f.call_id ?? "—"}</td>
                        <td className="py-2 px-3 text-rose-700">{f.error_message}</td>
                        <td className="py-2 px-3 font-mono text-slate-600">{f.raw_preview_masked}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Batch History */}
      <div className="bg-white rounded-xl border border-slate-200/80 overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100">
          <h3 className="text-[14.5px] font-semibold text-slate-900">Batch Processing History</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 border-b border-slate-100">
              <tr>
                <th className="py-2.5 px-4">Batch ID</th>
                <th className="py-2.5 px-3">Filename</th>
                <th className="py-2.5 px-3">Source</th>
                <th className="py-2.5 px-3">Processed</th>
                <th className="py-2.5 px-3">Failed</th>
                <th className="py-2.5 px-3">Flagged</th>
                <th className="py-2.5 px-3">Duration</th>
                <th className="py-2.5 px-4">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {jobs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-6 text-center text-slate-400">
                    No batch jobs executed yet.
                  </td>
                </tr>
              ) : (
                jobs.map((j) => (
                  <tr
                    key={j.batch_id}
                    onClick={() => inspectJob(j.batch_id)}
                    className="hover:bg-slate-50 cursor-pointer"
                  >
                    <td className="py-2.5 px-4 font-semibold text-blue-700">{j.batch_id}</td>
                    <td className="py-2.5 px-3 text-slate-700">{j.filename}</td>
                    <td className="py-2.5 px-3">
                      <SourceBadge source={j.data_source} />
                    </td>
                    <td className="py-2.5 px-3 tabular-nums">{j.succeeded_records.toLocaleString()}</td>
                    <td className="py-2.5 px-3 tabular-nums">{j.failed_records}</td>
                    <td className="py-2.5 px-3 tabular-nums">{j.flagged_records.toLocaleString()}</td>
                    <td className="py-2.5 px-3 tabular-nums">{j.duration_ms.toFixed(1)} ms</td>
                    <td className="py-2.5 px-4">
                      <StatusBadge status={j.status} />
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

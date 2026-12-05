import { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Play, ShieldAlert, Sparkles } from "lucide-react";
import { api } from "../api/client";
import type { AnalyzeResponse, SampleCall, ViolationFinding } from "../types";
import { SeverityBadge, StatusBadge } from "../components/StatusBadges";

interface ConversationsPageProps {
  selectedCallId: string | null;
  onAnalysisComplete: () => void;
}

function HighlightedTranscript({
  text,
  findings,
}: {
  text: string;
  findings: ViolationFinding[];
}) {
  if (!text) {
    return <span className="text-slate-400 italic">Empty transcript</span>;
  }
  const validSpans = findings
    .filter((f) => f.end_char > f.start_char && f.start_char >= 0 && f.end_char <= text.length)
    .sort((a, b) => a.start_char - b.start_char);

  if (validSpans.length === 0) {
    return <pre className="whitespace-pre-wrap font-sans text-[13px] leading-relaxed text-slate-700">{text}</pre>;
  }

  const segments: Array<{ text: string; highlight?: ViolationFinding }> = [];
  let cursor = 0;
  for (const span of validSpans) {
    if (span.start_char < cursor) continue;
    if (span.start_char > cursor) {
      segments.push({ text: text.slice(cursor, span.start_char) });
    }
    segments.push({ text: text.slice(span.start_char, span.end_char), highlight: span });
    cursor = span.end_char;
  }
  if (cursor < text.length) {
    segments.push({ text: text.slice(cursor) });
  }

  return (
    <div className="whitespace-pre-wrap text-[13px] leading-relaxed text-slate-800">
      {segments.map((seg, idx) =>
        seg.highlight ? (
          <mark
            key={idx}
            title={`${seg.highlight.category} (${Math.round(seg.highlight.confidence * 100)}%)`}
            className={`px-1 py-0.5 rounded border ${
              seg.highlight.is_confirmed
                ? "bg-rose-100/90 text-rose-900 border-rose-300"
                : "bg-amber-100/90 text-amber-900 border-amber-300"
            }`}
          >
            {seg.text}
          </mark>
        ) : (
          <span key={idx}>{seg.text}</span>
        )
      )}
    </div>
  );
}

export function ConversationsPage({
  selectedCallId,
  onAnalysisComplete,
}: ConversationsPageProps) {
  const [samples, setSamples] = useState<SampleCall[]>([]);
  const [callId, setCallId] = useState("CALL-LIVE-001");
  const [agentId, setAgentId] = useState("voice-agent-01");
  const [channel, setChannel] = useState("inbound_voice");
  const [transcript, setTranscript] = useState(
    "Agent: Thank you for calling Yubi Wealth. Please confirm your PAN or Aadhaar to proceed.\n" +
      "Customer: My PAN is ABCDE1234F and Aadhaar is 3948 5821 4410.\n" +
      "Agent: Thanks! I can offer 100% guaranteed approval today."
  );

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AnalyzeResponse | null>(null);

  useEffect(() => {
    api.getSamples().then((res) => setSamples(res.samples)).catch(() => {});
  }, []);

  useEffect(() => {
    if (!selectedCallId) return;
    api
      .getCallDetail(selectedCallId)
      .then((detail) => {
        setCallId(detail.call_id);
        setAgentId(detail.agent_id);
        setChannel(detail.channel);
        setTranscript(detail.masked_transcript);
        setResult({
          call_id: detail.call_id,
          agent_id: detail.agent_id,
          channel: detail.channel,
          data_source: detail.data_source,
          policy_version: detail.policy_version,
          risk_score: detail.risk_score,
          severity: detail.severity as AnalyzeResponse["severity"],
          status: detail.status as AnalyzeResponse["status"],
          masked_transcript: detail.masked_transcript,
          confirmed_violations: detail.confirmed_violations,
          uncertain_signals: detail.uncertain_signals,
          pii_matches: [],
          recommended_action: detail.action_taken,
          alert_required: detail.severity === "high" || detail.severity === "critical",
          processing_time_ms: detail.processing_time_ms,
          idempotent_hit: false,
        });
      })
      .catch((err: Error) => setError(err.message));
  }, [selectedCallId]);

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const resp = await api.analyzeCall({
        call_id: callId.trim() || `CALL-${Date.now()}`,
        transcript,
        agent_id: agentId,
        channel,
        data_source: "production",
      });
      setResult(resp);
      onAnalysisComplete();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Analysis failed");
    } finally {
      setSubmitting(false);
    }
  };

  const loadSample = (sample: SampleCall) => {
    setCallId(sample.call_id);
    setAgentId(sample.agent_id);
    setChannel(sample.channel);
    setTranscript(sample.transcript);
    setError(null);
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      {/* Left: Input & Sample Selection */}
      <div className="lg:col-span-5 space-y-4">
        <div className="bg-white rounded-xl border border-slate-200/80 p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-[14.5px] font-semibold text-slate-900">Sample Conversations</h2>
            <span className="text-[11px] text-slate-500">Click to load</span>
          </div>
          <div className="grid grid-cols-2 gap-2 max-h-40 overflow-y-auto pr-1">
            {samples.map((s) => (
              <button
                key={s.call_id}
                type="button"
                onClick={() => loadSample(s)}
                className="text-left px-3 py-2 rounded-lg border border-slate-200 hover:border-blue-400 hover:bg-blue-50/40 transition-colors"
              >
                <div className="text-xs font-semibold text-slate-800">{s.call_id}</div>
                <div className="text-[11px] text-slate-500 truncate">{s.channel}</div>
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={handleAnalyze} className="bg-white rounded-xl border border-slate-200/80 p-5 space-y-3.5">
          <h2 className="text-[14.5px] font-semibold text-slate-900">Analyze Transcript</h2>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-[11.5px] font-medium text-slate-600 mb-1">Call ID</label>
              <input
                type="text"
                required
                value={callId}
                onChange={(e) => setCallId(e.target.value)}
                className="w-full px-3 py-1.5 text-xs border border-slate-200 rounded-lg focus:outline-none focus:border-blue-500"
              />
            </div>
            <div>
              <label className="block text-[11.5px] font-medium text-slate-600 mb-1">Agent ID</label>
              <input
                type="text"
                value={agentId}
                onChange={(e) => setAgentId(e.target.value)}
                className="w-full px-3 py-1.5 text-xs border border-slate-200 rounded-lg focus:outline-none focus:border-blue-500"
              />
            </div>
          </div>

          <div>
            <label className="block text-[11.5px] font-medium text-slate-600 mb-1">
              Voice Transcript (Agent / Customer turns)
            </label>
            <textarea
              rows={8}
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
              placeholder="Paste conversation transcript..."
              className="w-full px-3 py-2 text-[12.5px] border border-slate-200 rounded-lg focus:outline-none focus:border-blue-500 font-mono"
            />
          </div>

          {error && (
            <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2 px-4 rounded-lg bg-[#1D4ED8] hover:bg-blue-700 disabled:opacity-60 text-white text-xs font-semibold inline-flex items-center justify-center gap-2 transition-colors"
          >
            <Play className="w-3.5 h-3.5" />
            {submitting ? "Auditing Transcript..." : "Run Safety & Invariant Audit"}
          </button>
        </form>
      </div>

      {/* Right: Detailed Audit Output */}
      <div className="lg:col-span-7 space-y-4">
        {!result ? (
          <div className="bg-white rounded-xl border border-slate-200/80 p-10 text-center text-sm text-slate-500">
            Select a sample conversation or submit a transcript to view highlighted evidence, PII masking, and risk scoring.
          </div>
        ) : (
          <>
            {/* Summary Strip */}
            <div className="bg-white rounded-xl border border-slate-200/80 p-5">
              <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-slate-100">
                <div>
                  <div className="flex items-center gap-2.5">
                    <h3 className="text-base font-bold text-slate-900">{result.call_id}</h3>
                    <StatusBadge status={result.status} />
                    <SeverityBadge severity={result.severity} />
                    {result.idempotent_hit && (
                      <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-[11px] font-medium">
                        Idempotent Replay
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 mt-1">
                    Policy {result.policy_version} &middot; Processed in {result.processing_time_ms.toFixed(2)} ms
                  </p>
                </div>

                <div className="text-right">
                  <div className="text-[11px] uppercase tracking-wider text-slate-500 font-semibold">
                    Risk Score
                  </div>
                  <div className="text-2xl font-bold text-slate-900 tabular-nums">
                    {result.risk_score.toFixed(2)}
                  </div>
                </div>
              </div>

              {/* Risk Meter */}
              <div className="mt-3">
                <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className={`h-full transition-all ${
                      result.risk_score >= 0.7
                        ? "bg-rose-600"
                        : result.risk_score >= 0.35
                        ? "bg-amber-500"
                        : "bg-emerald-500"
                    }`}
                    style={{ width: `${Math.round(result.risk_score * 100)}%` }}
                  />
                </div>
              </div>

              {/* Recommended Corrective Action */}
              <div className="mt-4 p-3 rounded-lg bg-slate-50 border border-slate-200/80 flex items-start gap-2.5">
                {result.status === "compliant" ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 mt-0.5 shrink-0" />
                ) : (
                  <ShieldAlert className="w-4 h-4 text-rose-600 mt-0.5 shrink-0" />
                )}
                <div className="text-xs">
                  <span className="font-semibold text-slate-800">Recommended Action: </span>
                  <span className="text-slate-600">{result.recommended_action}</span>
                </div>
              </div>
            </div>

            {/* Masked & Highlighted Transcript */}
            <div className="bg-white rounded-xl border border-slate-200/80 p-5">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-[14px] font-semibold text-slate-900">
                  Masked Transcript &amp; Highlighted Evidence
                </h3>
                <span className="text-[11px] text-slate-500">
                  PII masked automatically (Invariant 2)
                </span>
              </div>
              <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                <HighlightedTranscript
                  text={result.masked_transcript}
                  findings={[...result.confirmed_violations, ...result.uncertain_signals]}
                />
              </div>
            </div>

            {/* Confirmed Violations & Uncertain Signals */}
            <div className="bg-white rounded-xl border border-slate-200/80 p-5 space-y-3">
              <h3 className="text-[14px] font-semibold text-slate-900">
                Policy Violations ({result.confirmed_violations.length} confirmed,{" "}
                {result.uncertain_signals.length} review-only)
              </h3>

              {result.confirmed_violations.length === 0 && result.uncertain_signals.length === 0 ? (
                <div className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-lg p-3">
                  No violations or uncertain signals detected. Conversation verified compliant.
                </div>
              ) : (
                <div className="space-y-2.5">
                  {result.confirmed_violations.map((v, idx) => (
                    <div
                      key={idx}
                      className="p-3.5 rounded-lg border border-rose-200/80 bg-rose-50/40 space-y-1.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-semibold text-slate-900">{v.category}</span>
                          <span className="text-[11px] px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-600">
                            {v.policy_code}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="text-[11px] font-medium text-slate-600">
                            Confidence: {(v.confidence * 100).toFixed(0)}%
                          </span>
                          <SeverityBadge severity={v.severity} />
                        </div>
                      </div>
                      <div className="text-xs text-slate-700 font-mono bg-white/90 px-2.5 py-1.5 rounded border border-slate-200/80">
                        {v.evidence_masked}
                      </div>
                      <div className="text-[11.5px] text-slate-600">
                        <strong>Action:</strong> {v.recommended_action}
                      </div>
                    </div>
                  ))}

                  {result.uncertain_signals.map((u, idx) => (
                    <div
                      key={`u-${idx}`}
                      className="p-3.5 rounded-lg border border-amber-200/80 bg-amber-50/40 space-y-1.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <Sparkles className="w-3.5 h-3.5 text-amber-600" />
                          <span className="text-xs font-semibold text-slate-900">
                            Uncertain Signal (Not Confirmed): {u.category}
                          </span>
                        </div>
                        <span className="text-[11px] font-medium text-amber-800">
                          Confidence: {(u.confidence * 100).toFixed(0)}% &middot; Review Only
                        </span>
                      </div>
                      <div className="text-xs text-slate-700 font-mono bg-white/90 px-2.5 py-1.5 rounded border border-amber-200/80">
                        {u.evidence_masked}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}

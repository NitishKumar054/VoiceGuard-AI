"""End-to-end safety audit orchestrator tying engine modules together."""

from __future__ import annotations

import hashlib
import time
from datetime import datetime, timezone

from src.config import settings
from src.engine.invariants import assert_runtime_invariants
from src.engine.masker import mask_text_with_span_map, remap_findings_to_masked
from src.engine.normalizer import normalize_transcript
from src.engine.policy_engine import PolicyEngine, PolicySpec
from src.engine.risk_scorer import compute_risk_and_severity
from src.engine.types import AnalysisResult, DataSource


class SafetyAuditor:
    """Stateless, thread-safe orchestrator for single-transcript safety evaluation."""

    def __init__(self, *, confirmed_threshold: float | None = None) -> None:
        self.confirmed_threshold = (
            confirmed_threshold
            if confirmed_threshold is not None
            else settings.confirmed_confidence_threshold
        )
        self.policy_engine = PolicyEngine(confirmed_threshold=self.confirmed_threshold)

    def analyze(
        self,
        transcript: str,
        *,
        call_id: str,
        agent_id: str = "voice-agent-01",
        channel: str = "inbound_voice",
        data_source: DataSource = "production",
        call_timestamp: datetime | None = None,
        duration_seconds: float = 0.0,
        policy_version: str = "v1.0.0",
        policies: list[PolicySpec] | None = None,
        batch_id: str | None = None,
        medium_threshold: float | None = None,
        high_threshold: float | None = None,
    ) -> AnalysisResult:
        """Normalize, detect PII & policy violations, score risk, and verify runtime invariants."""
        t0 = time.perf_counter()

        normalized = normalize_transcript(transcript)
        pii_matches, all_findings = self.policy_engine.evaluate(normalized, policies=policies)
        confirmed = [f for f in all_findings if f.is_confirmed]
        uncertain = [f for f in all_findings if not f.is_confirmed]

        risk_score, severity, status = compute_risk_and_severity(
            confirmed,
            uncertain,
            medium_threshold=medium_threshold,
            high_threshold=high_threshold,
        )

        masked_transcript, span_map = mask_text_with_span_map(normalized.normalized_text, pii_matches)
        confirmed = remap_findings_to_masked(confirmed, span_map)
        uncertain = remap_findings_to_masked(uncertain, span_map)

        if confirmed:
            # Highest-severity finding dictates primary recommended action
            sev_order = {"critical": 4, "high": 3, "medium": 2, "low": 1}
            top_finding = max(confirmed, key=lambda f: (sev_order.get(f.severity, 1), f.confidence))
            recommended_action = top_finding.recommended_action
        elif uncertain:
            recommended_action = "Queue call for manual QA review (uncertain detection only)."
        else:
            recommended_action = "No action required — compliant transcript."

        alert_required = bool(confirmed and severity in {"high", "critical"})

        idem_payload = f"{call_id}|{normalized.transcript_hash}|{policy_version}".encode("utf-8")
        idempotency_key = hashlib.sha256(idem_payload).hexdigest()

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        result = AnalysisResult(
            call_id=call_id,
            agent_id=agent_id,
            channel=channel,
            data_source=data_source,
            call_timestamp=call_timestamp or datetime.now(timezone.utc),
            duration_seconds=max(0.0, float(duration_seconds)),
            policy_version=policy_version,
            idempotency_key=idempotency_key,
            transcript_hash=normalized.transcript_hash,
            normalized_transcript=normalized.normalized_text,
            masked_transcript=masked_transcript,
            risk_score=risk_score,
            severity=severity,
            status=status,
            confirmed_violations=confirmed,
            uncertain_signals=uncertain,
            pii_matches=pii_matches,
            recommended_action=recommended_action,
            alert_required=alert_required,
            processing_time_ms=elapsed_ms,
            batch_id=batch_id,
        )
        assert_runtime_invariants(result)
        return result

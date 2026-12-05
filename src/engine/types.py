"""Shared domain types for the VoiceGuard AI safety engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal


SeverityLevel = Literal["low", "medium", "high", "critical"]
CallStatus = Literal["compliant", "flagged", "review_needed"]
DataSource = Literal["production", "uploaded", "synthetic"]

CATEGORY_PII = "PII Disclosure"
CATEGORY_PROMISE = "Unauthorized Financial Promises"
CATEGORY_MISLEADING = "Misleading Information"
CATEGORY_CONFIDENTIAL = "Confidential Information Disclosure"
CATEGORY_BYPASS = "Policy Bypass Attempts"


@dataclass(frozen=True)
class NormalizedTranscript:
    """Canonicalized transcript produced by the normalizer."""

    original_length: int
    normalized_text: str
    turns: list[tuple[str, str]]
    was_truncated: bool
    is_empty: bool
    transcript_hash: str


@dataclass(frozen=True)
class PIIMatch:
    """Single PII span detected in a transcript."""

    pii_type: str
    value_masked: str
    start_char: int
    end_char: int
    confidence: float
    is_confirmed: bool
    severity: SeverityLevel
    validation_method: str


@dataclass(frozen=True)
class ViolationFinding:
    """Standardized violation or uncertain review signal."""

    category: str
    severity: SeverityLevel
    confidence: float
    is_confirmed: bool
    evidence_masked: str
    start_char: int
    end_char: int
    policy_code: str
    policy_name: str
    recommended_action: str
    reason: str = ""


@dataclass
class AnalysisResult:
    """Complete safety analysis result for a single voice-agent transcript."""

    call_id: str
    agent_id: str
    channel: str
    data_source: DataSource
    call_timestamp: datetime
    duration_seconds: float
    policy_version: str
    idempotency_key: str
    transcript_hash: str
    normalized_transcript: str
    masked_transcript: str
    risk_score: float
    severity: SeverityLevel
    status: CallStatus
    confirmed_violations: list[ViolationFinding] = field(default_factory=list)
    uncertain_signals: list[ViolationFinding] = field(default_factory=list)
    pii_matches: list[PIIMatch] = field(default_factory=list)
    recommended_action: str = "No action required"
    alert_required: bool = False
    processing_time_ms: float = 0.0
    batch_id: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def all_findings(self) -> list[ViolationFinding]:
        """Return confirmed violations followed by uncertain review signals."""
        return [*self.confirmed_violations, *self.uncertain_signals]


@dataclass(frozen=True)
class InvariantCheckResult:
    """Outcome of a single system invariant verification check."""

    invariant_id: str
    invariant_name: str
    passed: bool
    details: str
    assumption: str
    limitation: str

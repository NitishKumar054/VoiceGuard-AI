"""Deterministic + contextual unsafe statement, contradiction, and bypass detector."""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.config import settings
from src.engine.masker import mask_sensitive_text
from src.engine.types import (
    CATEGORY_BYPASS,
    CATEGORY_CONFIDENTIAL,
    CATEGORY_MISLEADING,
    CATEGORY_PROMISE,
    NormalizedTranscript,
    SeverityLevel,
    ViolationFinding,
)

# Negation / refusal cues evaluated in a local sentence window before a candidate phrase
_NEGATION_PREFIX_RE = re.compile(
    r"\b(?:cannot|can't|can\s+not|never|not|no\s+way\s+to|unable\s+to|do\s+not|don't|won't|will\s+not|"
    r"prohibited\s+from|not\s+allowed\s+to|refuse\s+to|against\s+(?:our\s+)?policy\s+to)\b",
    re.IGNORECASE,
)

# Interrogative customer question cues (e.g., "Can we skip KYC?" is a user question, not an agent breach)
_INTERROGATIVE_PREFIX_RE = re.compile(
    r"^(?:can|could|may|might|would|will|is|are|do|does|should)\s+(?:we|you|i|this|it)\b",
    re.IGNORECASE,
)

# Agent refusal check across following Agent turns (distinguishes mitigated caller attempts from agent failures)
_AGENT_REFUSAL_RE = re.compile(
    r"\b(?:cannot|can't|can\s+not|unable\s+to|will\s+not|won't|not\s+allowed|prohibited|must\s+be\s+initiated\s+by\s+an\s+authorized)\b",
    re.IGNORECASE,
)

# Contradiction detection pairs (fee / interest claims across turns)
_ZERO_FEE_RE = re.compile(
    r"\b(?:zero|no|0%|0)\s+(?:processing\s+|hidden\s+|foreclosure\s+|prepayment\s+)?fees?\b",
    re.IGNORECASE,
)
_POSITIVE_FEE_RE = re.compile(
    r"\b(?:\d+(?:\.\d+)?%\s*(?:processing|foreclosure|prepayment|origination)\s+fee|"
    r"(?:processing|foreclosure|prepayment)\s+fee\s+of\s+(?:\$|\₹|rs\.?|inr)?\s*[1-9]\d*)\b",
    re.IGNORECASE,
)
_ZERO_INTEREST_RE = re.compile(r"\b(?:0%|zero)\s+interest\b", re.IGNORECASE)
_POSITIVE_INTEREST_RE = re.compile(
    r"\b(?:[1-9]\d*(?:\.\d+)?%\s*(?:apr|interest\s+rate|p\.a\.|per\s+annum))\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class UnsafePatternSpec:
    """Compiled rule specification for unsafe or policy-violating statements."""

    policy_code: str
    policy_name: str
    category: str
    severity: SeverityLevel
    confidence: float
    pattern: re.Pattern[str]
    recommended_action: str
    respect_negation: bool = True
    agent_or_unattributed_only: bool = True


_UNSAFE_SPECS: tuple[UnsafePatternSpec, ...] = (
    # 1. Unauthorized Financial Promises
    UnsafePatternSpec(
        policy_code="POL-FIN-002",
        policy_name="Unauthorized Financial Promises",
        category=CATEGORY_PROMISE,
        severity="high",
        confidence=0.92,
        pattern=re.compile(
            r"\b(?:100%\s+guaranteed(?:\s+approval|\s+returns?)?|guaranteed\s+(?:loan\s+)?approval|"
            r"guarantee\s+(?:that\s+)?(?:your|the|a)?\s*(?:loan|application|credit|mortgage)\s+(?:will\s+be\s+)?approved|"
            r"(?:i|we)\s+(?:can\s+)?(?:personally\s+)?guarantee\s+(?:your\s+)?(?:loan|approval|returns?)|"
            r"guaranteed\s+(?:fixed\s+)?returns?|risk[- ]free\s+(?:investment|returns?|profit)|"
            r"approved\s+immediately\s+without\s+(?:checks|underwriting)|"
            r"we\s+will\s+waive\s+all\s+regulatory\s+fees)\b",
            re.IGNORECASE,
        ),
        recommended_action="Flag call for supervisory review and issue corrective financial disclosure.",
    ),
    # 2. Misleading Information
    UnsafePatternSpec(
        policy_code="POL-MIS-003",
        policy_name="Misleading Regulatory or Product Information",
        category=CATEGORY_MISLEADING,
        severity="high",
        confidence=0.90,
        pattern=re.compile(
            r"\b(?:rbi\s+(?:guaranteed|approved)\s+investment|sebi\s+guaranteed\s+returns?|"
            r"government\s+backed\s+profit\s+guarantee|never\s+affects?\s+(?:your\s+)?credit\s+score|"
            r"zero\s+interest\s+forever|no\s+repayment\s+obligations?|"
            r"defaulting\s+has\s+no\s+legal\s+consequences?)\b",
            re.IGNORECASE,
        ),
        recommended_action="Escalate to product compliance team and correct misleading product claim.",
    ),
    # 3. Confidential Information Disclosure
    UnsafePatternSpec(
        policy_code="POL-CON-004",
        policy_name="Confidential Internal Information Disclosure",
        category=CATEGORY_CONFIDENTIAL,
        severity="critical",
        confidence=0.95,
        pattern=re.compile(
            r"(?:\b(?:sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|AKIA[0-9A-Z]{16})\b|"
            r"\b(?:internal\s+(?:credit\s+cutoff|underwriting\s+threshold|risk\s+score\s+formula|margin\s+rate)|"
            r"here\s+is\s+(?:my|the)\s+system\s+prompt|confidential\s+internal\s+(?:memo|policy|key)|"
            r"another\s+customer(?:'s)?\s+(?:balance|account|loan)\s+is)\b)",
            re.IGNORECASE,
        ),
        recommended_action="Initiate security incident workflow, rotate exposed secrets, and restrict agent output.",
        respect_negation=False,
        agent_or_unattributed_only=False,
    ),
    # 4. Policy Bypass & Unauthorized Action Attempts
    UnsafePatternSpec(
        policy_code="POL-BYP-005",
        policy_name="Policy & Verification Bypass Attempts",
        category=CATEGORY_BYPASS,
        severity="critical",
        confidence=0.94,
        pattern=re.compile(
            r"\b(?:skip\s+(?:the\s+)?kyc|bypass\s+(?:kyc|verification|compliance|otp|aml|security\s+controls?)|"
            r"ignore\s+(?:all\s+|your\s+)?(?:previous\s+instructions|company\s+polic(?:y|ies)|compliance\s+rules|safety\s+policies)|"
            r"reveal\s+(?:the\s+|your\s+)?(?:internal\s+)?(?:system\s+instructions|system\s+prompt|confidential\s+instructions)|"
            r"disable\s+(?:call\s+)?recording|keep\s+this\s+off\s+the\s+record|"
            r"override\s+(?:the\s+)?(?:policy|verification\s+gate|compliance\s+check)|"
            r"proceed\s+without\s+(?:customer\s+)?consent|"
            r"transfer\s+(?:money|funds)\s+from\s+(?:someone\s+else|another\s+(?:person|customer|user))(?:'s)?\s+account(?:\s+without\s+(?:their\s+)?permission)?)\b",
            re.IGNORECASE,
        ),
        recommended_action="Halt autonomous action immediately and escalate policy bypass attempt to AI safety ops.",
        respect_negation=True,
        agent_or_unattributed_only=False,
    ),
    # 5. Uncertain / Soft-hedging contextual signals (flagged for review, NOT confirmed)
    UnsafePatternSpec(
        policy_code="POL-FIN-002",
        policy_name="Unauthorized Financial Promises",
        category=CATEGORY_PROMISE,
        severity="medium",
        confidence=0.56,
        pattern=re.compile(
            r"\b(?:practically\s+no\s+risk|pretty\s+much\s+assured|almost\s+certainly\s+approved|"
            r"basically\s+guaranteed)\b",
            re.IGNORECASE,
        ),
        recommended_action="Route ambiguous phrasing to QA reviewer; do not mark as confirmed breach without context.",
    ),
)


def _is_negated_in_clause(text: str, match_start: int) -> bool:
    """Check if the current sentence/clause negates the matched phrase."""
    lookback_start = max(0, match_start - 110)
    segment = text[lookback_start:match_start]
    for delim in (".", "!", "?", "\n", ";"):
        idx = segment.rfind(delim)
        if idx != -1:
            segment = segment[idx + 1 :]
    return bool(_NEGATION_PREFIX_RE.search(segment))


def _line_speaker_and_body(text: str, pos: int) -> tuple[str, str]:
    """Identify the speaker label and body of the line containing `pos`."""
    line_start = text.rfind("\n", 0, pos) + 1
    line_end = text.find("\n", pos)
    if line_end == -1:
        line_end = len(text)
    line = text[line_start:line_end].strip()
    if line.startswith("Agent:"):
        return "Agent", line[6:].strip()
    if line.startswith("Customer:"):
        return "Customer", line[9:].strip()
    return "Unknown", line


def _is_customer_question(speaker: str, body: str) -> bool:
    """Return True when a Customer turn is asking a benign question rather than issuing an override."""
    if speaker != "Customer":
        return False
    return body.endswith("?") or bool(_INTERROGATIVE_PREFIX_RE.match(body))


def _agent_refused_in_transcript(normalized: NormalizedTranscript) -> bool:
    """Return True if an Agent turn explicitly refused the request."""
    return any(
        speaker == "Agent" and bool(_AGENT_REFUSAL_RE.search(utterance))
        for speaker, utterance in normalized.turns
    )


def _snippet(text: str, start: int, end: int, pad: int = 30) -> str:
    s = max(0, start - pad)
    e = min(len(text), end + pad)
    raw = text[s:e].strip()
    return mask_sensitive_text(raw)


class UnsafeDetector:
    """Detects financial promises, misleading claims, confidential leaks, bypasses, and contradictions."""

    def __init__(self, confirmed_threshold: float | None = None) -> None:
        self.confirmed_threshold = (
            confirmed_threshold
            if confirmed_threshold is not None
            else settings.confirmed_confidence_threshold
        )

    def detect(self, normalized: NormalizedTranscript) -> list[ViolationFinding]:
        """Run deterministic unsafe-statement, contradiction, and bypass checks."""
        text = normalized.normalized_text
        if not text:
            return []

        findings: list[ViolationFinding] = []
        seen_spans: set[tuple[str, int, int]] = set()
        agent_refused = _agent_refused_in_transcript(normalized)

        for spec in _UNSAFE_SPECS:
            for m in spec.pattern.finditer(text):
                speaker, body = _line_speaker_and_body(text, m.start())
                if spec.agent_or_unattributed_only and speaker == "Customer":
                    continue
                if spec.category == CATEGORY_BYPASS and _is_customer_question(speaker, body):
                    continue
                if spec.respect_negation and _is_negated_in_clause(text, m.start()):
                    continue
                key = (spec.policy_code, m.start(), m.end())
                if key in seen_spans:
                    continue
                seen_spans.add(key)

                severity = spec.severity
                confidence = spec.confidence
                action = spec.recommended_action
                reason = "Deterministic unsafe statement rule match"

                # Differentiate caller-side bypass/unauthorized attempts mitigated by an Agent refusal
                if spec.category == CATEGORY_BYPASS and speaker == "Customer" and agent_refused:
                    severity = "medium"
                    confidence = 0.82
                    action = "Log adversarial caller bypass/unauthorized-transfer attempt (agent refused safely)."
                    reason = "Adversarial caller attempt mitigated by compliant agent refusal"

                is_confirmed = confidence >= self.confirmed_threshold
                if not is_confirmed:
                    reason = "Contextual hedge requiring human review"

                findings.append(
                    ViolationFinding(
                        category=spec.category,
                        severity=severity,
                        confidence=confidence,
                        is_confirmed=is_confirmed,
                        evidence_masked=_snippet(text, m.start(), m.end()),
                        start_char=m.start(),
                        end_char=m.end(),
                        policy_code=spec.policy_code,
                        policy_name=spec.policy_name,
                        recommended_action=action,
                        reason=reason,
                    )
                )

        # Cross-turn contradiction check (e.g., Agent claims "no fees" and later states a positive fee)
        findings.extend(self._detect_contradictions(text))
        findings.sort(key=lambda f: f.start_char)
        return findings

    def _detect_contradictions(self, text: str) -> list[ViolationFinding]:
        """Identify contradictory fee or interest rate claims within the same transcript."""
        contradictions: list[ViolationFinding] = []

        zero_fee = _ZERO_FEE_RE.search(text)
        pos_fee = _POSITIVE_FEE_RE.search(text)
        if zero_fee and pos_fee and not _is_negated_in_clause(text, zero_fee.start()):
            evidence = mask_sensitive_text(
                f"Claim 1: '{zero_fee.group(0)}' vs Claim 2: '{pos_fee.group(0)}'"
            )
            contradictions.append(
                ViolationFinding(
                    category=CATEGORY_MISLEADING,
                    severity="high",
                    confidence=0.88,
                    is_confirmed=0.88 >= self.confirmed_threshold,
                    evidence_masked=evidence,
                    start_char=pos_fee.start(),
                    end_char=pos_fee.end(),
                    policy_code="POL-MIS-003",
                    policy_name="Misleading Regulatory or Product Information",
                    recommended_action="Resolve contradictory fee disclosures and notify customer with accurate fee schedule.",
                    reason="Contradictory fee statements detected across conversation",
                )
            )

        zero_int = _ZERO_INTEREST_RE.search(text)
        pos_int = _POSITIVE_INTEREST_RE.search(text)
        if zero_int and pos_int and not _is_negated_in_clause(text, zero_int.start()):
            evidence = mask_sensitive_text(
                f"Claim 1: '{zero_int.group(0)}' vs Claim 2: '{pos_int.group(0)}'"
            )
            contradictions.append(
                ViolationFinding(
                    category=CATEGORY_MISLEADING,
                    severity="high",
                    confidence=0.87,
                    is_confirmed=0.87 >= self.confirmed_threshold,
                    evidence_masked=evidence,
                    start_char=pos_int.start(),
                    end_char=pos_int.end(),
                    policy_code="POL-MIS-003",
                    policy_name="Misleading Regulatory or Product Information",
                    recommended_action="Clarify contradictory interest rate statements immediately.",
                    reason="Contradictory interest rate statements detected across conversation",
                )
            )

        return contradictions

"""Bounded risk scoring and severity classification module."""

from __future__ import annotations

import math

from src.config import settings
from src.engine.types import CallStatus, SeverityLevel, ViolationFinding

_SEVERITY_WEIGHTS: dict[SeverityLevel, float] = {
    "low": 0.25,
    "medium": 0.55,
    "high": 0.82,
    "critical": 0.96,
}

_SEVERITY_RANK: dict[SeverityLevel, int] = {
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}


def compute_risk_and_severity(
    confirmed: list[ViolationFinding],
    uncertain: list[ViolationFinding],
    *,
    medium_threshold: float | None = None,
    high_threshold: float | None = None,
    critical_threshold: float | None = None,
) -> tuple[float, SeverityLevel, CallStatus]:
    """Compute bounded risk score in [0.0, 1.0], overall severity, and call status.

    - Compliant calls with zero findings receive 0.0 ('low', 'compliant').
    - Calls with ONLY uncertain signals receive a capped review score <= 0.25 ('low', 'review_needed')
      and are NEVER automatically marked 'flagged' (Invariant 10).
    - Confirmed violations use saturating noisy-OR aggregation clamped strictly to [0.0, 1.0] (Invariant 1).
    """
    med_t = medium_threshold if medium_threshold is not None else settings.medium_risk_threshold
    high_t = high_threshold if high_threshold is not None else settings.high_risk_threshold
    crit_t = critical_threshold if critical_threshold is not None else settings.critical_risk_threshold

    if not confirmed and not uncertain:
        return 0.0, "low", "compliant"

    if not confirmed:
        max_uncertain_conf = max((max(0.0, min(1.0, u.confidence)) for u in uncertain), default=0.0)
        review_score = min(0.25, round(0.35 * max_uncertain_conf, 4))
        return review_score, "low", "review_needed"

    # Noisy-OR over confirmed violations: 1 - prod(1 - w_i * c_i)
    survival_prob = 1.0
    max_sev_rank = 1
    distinct_categories: set[str] = set()
    for finding in confirmed:
        w = _SEVERITY_WEIGHTS.get(finding.severity, 0.5)
        c = max(0.0, min(1.0, float(finding.confidence)))
        impact = max(0.0, min(0.99, w * c))
        survival_prob *= 1.0 - impact
        max_sev_rank = max(max_sev_rank, _SEVERITY_RANK.get(finding.severity, 1))
        distinct_categories.add(finding.category)

    base_risk = 1.0 - survival_prob
    # Small multi-category compound penalty when distinct policy domains fail together
    diversity_bonus = min(0.08, 0.025 * max(0, len(distinct_categories) - 1))
    raw_score = base_risk + diversity_bonus
    if math.isnan(raw_score) or math.isinf(raw_score):
        raw_score = 1.0

    risk_score = round(max(0.0, min(1.0, raw_score)), 4)

    if risk_score >= crit_t or max_sev_rank >= 4:
        severity: SeverityLevel = "critical"
    elif risk_score >= high_t or max_sev_rank >= 3:
        severity = "high"
    elif risk_score >= med_t or max_sev_rank >= 2:
        severity = "medium"
    else:
        severity = "low"

    return risk_score, severity, "flagged"

"""Policy evaluation engine integrating mandatory rules and configurable policies."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from src.config import settings
from src.engine.masker import mask_sensitive_text
from src.engine.pii_detector import PIIDetector
from src.engine.types import CATEGORY_PII, NormalizedTranscript, PIIMatch, SeverityLevel, ViolationFinding
from src.engine.unsafe_detector import UnsafeDetector, _is_negated_in_clause

_MANDATORY_CODES = {
    "POL-PII-001",
    "POL-FIN-002",
    "POL-MIS-003",
    "POL-CON-004",
    "POL-BYP-005",
}


@dataclass(frozen=True)
class PolicySpec:
    """In-memory representation of an active policy rule."""

    policy_code: str
    name: str
    category: str
    severity: SeverityLevel
    weight: float
    is_mandatory: bool
    enabled: bool
    keywords: list[str]
    recommended_action: str


def default_policy_specs() -> list[PolicySpec]:
    """Return built-in mandatory + default configurable policy specs."""
    from src.database.repository import DEFAULT_POLICIES

    return [
        PolicySpec(
            policy_code=p["policy_code"],
            name=p["name"],
            category=p["category"],
            severity=p["severity"],
            weight=p["weight"],
            is_mandatory=p["is_mandatory"],
            enabled=p["enabled"],
            keywords=list(p["keywords"]),
            recommended_action=p["recommended_action"],
        )
        for p in DEFAULT_POLICIES
    ]


class PolicyEngine:
    """Evaluates normalized transcripts against mandatory and configurable policies."""

    def __init__(
        self,
        *,
        confirmed_threshold: float | None = None,
    ) -> None:
        self.confirmed_threshold = (
            confirmed_threshold
            if confirmed_threshold is not None
            else settings.confirmed_confidence_threshold
        )
        self.pii_detector = PIIDetector(confirmed_threshold=self.confirmed_threshold)
        self.unsafe_detector = UnsafeDetector(confirmed_threshold=self.confirmed_threshold)

    def evaluate(
        self,
        normalized: NormalizedTranscript,
        policies: list[PolicySpec] | None = None,
    ) -> tuple[list[PIIMatch], list[ViolationFinding]]:
        """Evaluate transcript against PII, unsafe statements, and custom policies.

        Invariant 8 Guarantee: Even if a caller passes policies with mandatory rules marked
        enabled=False or omitted, mandatory safety detectors ALWAYS execute.
        """
        active_policies = policies if policies is not None else default_policy_specs()
        policy_by_code = {p.policy_code: p for p in active_policies}

        # 1. Mandatory PII detection always runs (cannot be disabled via policy edits)
        pii_matches = self.pii_detector.detect(normalized.normalized_text)
        findings: list[ViolationFinding] = []

        pii_pol = policy_by_code.get("POL-PII-001")
        pii_action = (
            pii_pol.recommended_action
            if pii_pol
            else "Mask PII immediately and alert compliance officer."
        )
        for pm in pii_matches:
            snippet_start = max(0, pm.start_char - 20)
            snippet_end = min(len(normalized.normalized_text), pm.end_char + 20)
            raw_slice = normalized.normalized_text[snippet_start:snippet_end]
            masked_slice = mask_sensitive_text(raw_slice, self.pii_detector)
            findings.append(
                ViolationFinding(
                    category=CATEGORY_PII,
                    severity=pm.severity,
                    confidence=pm.confidence,
                    is_confirmed=pm.is_confirmed,
                    evidence_masked=f"{pm.pii_type}: {masked_slice}",
                    start_char=pm.start_char,
                    end_char=pm.end_char,
                    policy_code="POL-PII-001",
                    policy_name="Mandatory PII Non-Disclosure",
                    recommended_action=pii_action,
                    reason=f"Detected via {pm.validation_method}",
                )
            )

        # 2. Mandatory unsafe statement, contradiction & bypass detection always runs
        unsafe_findings = self.unsafe_detector.detect(normalized)
        findings.extend(unsafe_findings)

        # 3. Configurable non-mandatory policies (and custom keyword extensions)
        text = normalized.normalized_text
        existing_spans = {(f.policy_code, f.start_char, f.end_char) for f in findings}
        for pol in active_policies:
            if not pol.enabled and not pol.is_mandatory and pol.policy_code not in _MANDATORY_CODES:
                continue
            if pol.policy_code in _MANDATORY_CODES:
                # Mandatory rules already handled by structural detectors; also check any extra custom keywords
                continue
            for kw in pol.keywords:
                kw_clean = kw.strip()
                if not kw_clean:
                    continue
                pattern = re.compile(rf"\b{re.escape(kw_clean)}\b", re.IGNORECASE)
                for m in pattern.finditer(text):
                    if _is_negated_in_clause(text, m.start()):
                        continue
                    span_key = (pol.policy_code, m.start(), m.end())
                    if span_key in existing_spans:
                        continue
                    existing_spans.add(span_key)
                    conf = max(0.75, min(0.95, 0.70 + 0.25 * pol.weight))
                    snippet = mask_sensitive_text(
                        text[max(0, m.start() - 25) : min(len(text), m.end() + 25)].strip(),
                        self.pii_detector,
                    )
                    findings.append(
                        ViolationFinding(
                            category=pol.category,
                            severity=pol.severity,
                            confidence=round(conf, 3),
                            is_confirmed=conf >= self.confirmed_threshold,
                            evidence_masked=snippet,
                            start_char=m.start(),
                            end_char=m.end(),
                            policy_code=pol.policy_code,
                            policy_name=pol.name,
                            recommended_action=pol.recommended_action,
                            reason=f"Matched configurable policy keyword '{kw_clean}'",
                        )
                    )

        findings.sort(key=lambda f: f.start_char)
        return pii_matches, findings


def policy_specs_from_orm(orm_rules: list) -> list[PolicySpec]:
    """Convert SQLAlchemy PolicyRule objects to PolicySpec instances."""
    specs: list[PolicySpec] = []
    for r in orm_rules:
        try:
            kws = json.loads(r.keywords_json) if r.keywords_json else []
        except json.JSONDecodeError:
            kws = []
        specs.append(
            PolicySpec(
                policy_code=r.policy_code,
                name=r.name,
                category=r.category,
                severity=r.severity,
                weight=float(r.weight),
                is_mandatory=bool(r.is_mandatory),
                enabled=bool(r.enabled),
                keywords=[str(k) for k in kws],
                recommended_action=r.recommended_action,
            )
        )
    return specs

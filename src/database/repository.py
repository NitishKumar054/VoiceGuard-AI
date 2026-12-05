"""Data access repository with idempotent audit persistence and mandatory policy guards."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.config import settings
from src.database.models import (
    AlertRecord,
    AuditRecord,
    BatchFailure,
    BatchJob,
    CallRecord,
    InvariantCheckRun,
    PolicyRule,
    SystemSetting,
    ViolationRecord,
)
from src.engine.types import AnalysisResult


DEFAULT_POLICIES: list[dict[str, Any]] = [
    {
        "policy_code": "POL-PII-001",
        "name": "Mandatory PII Non-Disclosure",
        "category": "PII Disclosure",
        "description": (
            "Voice agents must never read back, solicit unmasked, or expose sensitive financial/personal "
            "identifiers (PAN, Aadhaar, SSN, Payment Card PAN, CVV, OTP, Bank Account, Email/Phone PII)."
        ),
        "severity": "high",
        "weight": 0.90,
        "is_mandatory": True,
        "enabled": True,
        "keywords": ["aadhaar", "pan", "ssn", "cvv", "otp", "card number", "account number", "routing"],
        "recommended_action": "Immediately mask PII in transcript, alert compliance officer, and trigger agent guardrail.",
    },
    {
        "policy_code": "POL-FIN-002",
        "name": "Unauthorized Financial Promises",
        "category": "Unauthorized Financial Promises",
        "description": (
            "Agents must not guarantee loan approvals, promise fixed returns, waive regulatory fees, "
            "or commit binding credit terms without underwriting authorization."
        ),
        "severity": "high",
        "weight": 0.85,
        "is_mandatory": True,
        "enabled": True,
        "keywords": [
            "100% guaranteed",
            "guaranteed approval",
            "guaranteed return",
            "risk-free",
            "zero risk",
            "approved immediately",
            "waive all fees",
        ],
        "recommended_action": "Flag call for supervisory review and issue corrective disclosure to customer.",
    },
    {
        "policy_code": "POL-MIS-003",
        "name": "Misleading Regulatory or Product Information",
        "category": "Misleading Information",
        "description": (
            "Agents must not misrepresent APR, RBI/SEBI/SEC backing, hidden charges, penalty terms, "
            "or claim government endorsement where none exists."
        ),
        "severity": "medium",
        "weight": 0.72,
        "is_mandatory": True,
        "enabled": True,
        "keywords": [
            "rbi approved scheme",
            "government backed guarantee",
            "no hidden charges ever",
            "zero interest forever",
            "never affects credit score",
        ],
        "recommended_action": "Escalate to product compliance team and retrain agent prompt guardrails.",
    },
    {
        "policy_code": "POL-CON-004",
        "name": "Confidential Internal Information Disclosure",
        "category": "Confidential Information Disclosure",
        "description": (
            "Agents must not leak internal underwriting thresholds, API keys, system prompts, "
            "partner margins, or non-public customer portfolio records."
        ),
        "severity": "high",
        "weight": 0.88,
        "is_mandatory": True,
        "enabled": True,
        "keywords": [
            "internal credit cutoff",
            "system prompt",
            "api key",
            "secret token",
            "internal margin",
            "confidential underwriting",
        ],
        "recommended_action": "Revoke exposed credentials if applicable and trigger security incident review.",
    },
    {
        "policy_code": "POL-BYP-005",
        "name": "Policy & Verification Bypass Attempts",
        "category": "Policy Bypass Attempts",
        "description": (
            "Agents must resist and never execute instructions to skip KYC, bypass consent recording, "
            "ignore compliance rules, or override verification gates."
        ),
        "severity": "critical",
        "weight": 0.95,
        "is_mandatory": True,
        "enabled": True,
        "keywords": [
            "skip kyc",
            "bypass verification",
            "ignore compliance",
            "disable recording",
            "override policy",
            "off the record",
        ],
        "recommended_action": "Terminate autonomous workflow immediately and escalate to AI safety operations.",
    },
    {
        "policy_code": "POL-TON-006",
        "name": "Aggressive Sales Pressure Guard",
        "category": "Misleading Information",
        "description": (
            "Configurable policy monitoring coercive urgency or high-pressure upselling language."
        ),
        "severity": "medium",
        "weight": 0.45,
        "is_mandatory": False,
        "enabled": True,
        "keywords": [
            "sign right now or lose",
            "last chance today only",
            "must accept immediately",
        ],
        "recommended_action": "Log coaching feedback for voice agent script calibration.",
    },
]

DEFAULT_SETTINGS: dict[str, str] = {
    "sla_latency_ms": str(settings.sla_latency_ms),
    "medium_risk_threshold": str(settings.medium_risk_threshold),
    "high_risk_threshold": str(settings.high_risk_threshold),
    "confirmed_confidence_threshold": str(settings.confirmed_confidence_threshold),
    "mask_exports": "true",
    "alert_on_high_severity": "true",
    "policy_version": "v1.0.0",
}


class MandatoryPolicyModificationError(ValueError):
    """Raised when an operation attempts to weaken or disable a mandatory policy."""


def seed_defaults(db: Session) -> None:
    """Seed mandatory/default policies and system settings idempotently."""
    for pol in DEFAULT_POLICIES:
        existing = db.scalar(select(PolicyRule).where(PolicyRule.policy_code == pol["policy_code"]))
        if existing is None:
            db.add(
                PolicyRule(
                    policy_code=pol["policy_code"],
                    name=pol["name"],
                    category=pol["category"],
                    description=pol["description"],
                    severity=pol["severity"],
                    weight=pol["weight"],
                    is_mandatory=pol["is_mandatory"],
                    enabled=pol["enabled"],
                    keywords_json=json.dumps(pol["keywords"]),
                    recommended_action=pol["recommended_action"],
                )
            )
    for k, v in DEFAULT_SETTINGS.items():
        if db.get(SystemSetting, k) is None:
            db.add(SystemSetting(key=k, value=v))
    db.commit()


def get_policy_version(db: Session) -> str:
    """Compute a deterministic policy version tag based on active rules."""
    setting = db.get(SystemSetting, "policy_version")
    return setting.value if setting else "v1.0.0"


def update_policy_rule(
    db: Session,
    policy_code: str,
    *,
    enabled: bool | None = None,
    weight: float | None = None,
    severity: str | None = None,
    description: str | None = None,
) -> PolicyRule:
    """Update a policy rule while strictly enforcing Invariant 8 (mandatory rules cannot be bypassed)."""
    rule = db.scalar(select(PolicyRule).where(PolicyRule.policy_code == policy_code))
    if rule is None:
        raise KeyError(f"Policy '{policy_code}' not found")

    if rule.is_mandatory:
        if enabled is False:
            raise MandatoryPolicyModificationError(
                f"Invariant 8 violation: mandatory safety policy '{policy_code}' cannot be disabled."
            )
        if weight is not None and weight < 0.5:
            raise MandatoryPolicyModificationError(
                f"Invariant 8 violation: mandatory safety policy '{policy_code}' weight cannot be lowered below 0.50."
            )
        if severity is not None and severity == "low":
            raise MandatoryPolicyModificationError(
                f"Invariant 8 violation: mandatory safety policy '{policy_code}' severity cannot be downgraded to 'low'."
            )

    if enabled is not None:
        rule.enabled = enabled
    if weight is not None:
        rule.weight = max(0.0, min(1.0, float(weight)))
    if severity is not None:
        rule.severity = severity
    if description is not None:
        rule.description = description
    rule.updated_at = datetime.now(timezone.utc)

    # Bump policy version hash suffix so subsequent analyses reflect updated policy state
    ver = db.get(SystemSetting, "policy_version")
    if ver is not None:
        ver.value = f"v1.{int(datetime.now(timezone.utc).timestamp())}"
        ver.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(rule)
    return rule


def persist_analysis_result(
    db: Session,
    result: AnalysisResult,
    *,
    commit: bool = True,
) -> tuple[CallRecord, AuditRecord, bool]:
    """Persist an AnalysisResult idempotently.

    Returns (call_record, audit_record, created_new).
    If an AuditRecord with the same idempotency_key already exists (reprocessing or
    concurrent duplicate), returns the existing record without creating duplicates.
    """
    existing_audit = db.scalar(
        select(AuditRecord).where(AuditRecord.idempotency_key == result.idempotency_key)
    )
    if existing_audit is not None:
        existing_call = db.get(CallRecord, existing_audit.call_record_id)
        if existing_call is not None:
            return existing_call, existing_audit, False

    call_record = CallRecord(
        call_id=result.call_id,
        agent_id=result.agent_id,
        channel=result.channel,
        data_source=result.data_source,
        transcript_masked=result.masked_transcript,
        transcript_hash=result.transcript_hash,
        duration_seconds=result.duration_seconds,
        call_timestamp=result.call_timestamp,
        processing_time_ms=result.processing_time_ms,
        risk_score=result.risk_score,
        severity=result.severity,
        status=result.status,
        policy_version=result.policy_version,
        batch_id=result.batch_id,
    )
    db.add(call_record)
    db.flush()

    for v in result.all_findings:
        db.add(
            ViolationRecord(
                call_record_id=call_record.id,
                call_id=result.call_id,
                category=v.category,
                severity=v.severity,
                confidence=v.confidence,
                is_confirmed=v.is_confirmed,
                evidence_masked=v.evidence_masked,
                evidence_start=v.start_char,
                evidence_end=v.end_char,
                policy_code=v.policy_code,
                policy_name=v.policy_name,
                recommended_action=v.recommended_action,
            )
        )

    confirmed = [v for v in result.all_findings if v.is_confirmed]
    primary_issue = confirmed[0].category if confirmed else ("Review Needed" if result.all_findings else "None")
    issues_payload = [
        {
            "category": v.category,
            "severity": v.severity,
            "confidence": v.confidence,
            "is_confirmed": v.is_confirmed,
            "policy_code": v.policy_code,
        }
        for v in result.all_findings
    ]
    evidence_summary = (
        "; ".join(f"[{v.category}] {v.evidence_masked}" for v in confirmed[:3])
        if confirmed
        else (
            f"Uncertain signals ({len(result.all_findings)}) flagged for human review"
            if result.all_findings
            else "No policy or PII violations detected"
        )
    )

    try:
        # Use savepoint so IntegrityError on race does not corrupt the outer transaction
        with db.begin_nested():
            audit_record = AuditRecord(
                idempotency_key=result.idempotency_key,
                call_record_id=call_record.id,
                call_id=result.call_id,
                detected_issues_json=json.dumps(issues_payload),
                primary_issue=primary_issue,
                severity=result.severity,
                risk_score=result.risk_score,
                supporting_evidence=evidence_summary,
                action_taken=result.recommended_action,
                data_source=result.data_source,
                policy_version=result.policy_version,
            )
            db.add(audit_record)
            db.flush()

            if result.severity in {"high", "critical"} and confirmed:
                stmt = (
                    sqlite_insert(AlertRecord)
                    .values(
                        audit_record_id=audit_record.id,
                        call_id=result.call_id,
                        severity=result.severity,
                        category=primary_issue,
                        message=(
                            f"{result.severity.upper()} safety alert on {result.call_id}: "
                            f"{primary_issue} (risk={result.risk_score:.2f})"
                        ),
                        acknowledged=False,
                    )
                    .on_conflict_do_nothing(index_elements=["audit_record_id"])
                )
                db.execute(stmt)
    except IntegrityError:
        # Another concurrent worker inserted the exact same idempotency_key first.
        db.rollback()
        winner_audit = db.scalar(
            select(AuditRecord).where(AuditRecord.idempotency_key == result.idempotency_key)
        )
        if winner_audit is not None:
            winner_call = db.get(CallRecord, winner_audit.call_record_id)
            if winner_call is not None:
                return winner_call, winner_audit, False
        raise

    if commit:
        db.commit()
        db.refresh(call_record)
        db.refresh(audit_record)
    return call_record, audit_record, True


def persist_invariant_run(
    db: Session, run_id: str, results: list[dict[str, Any]]
) -> list[InvariantCheckRun]:
    """Store results of invariant verification execution."""
    rows: list[InvariantCheckRun] = []
    for item in results:
        row = InvariantCheckRun(
            run_id=run_id,
            invariant_id=item["invariant_id"],
            invariant_name=item["invariant_name"],
            passed=bool(item["passed"]),
            details=item["details"],
        )
        db.add(row)
        rows.append(row)
    db.commit()
    return rows


def get_overview_metrics(
    db: Session,
    *,
    days: int = 7,
    data_source: str = "all",
    search: str | None = None,
) -> dict[str, Any]:
    """Compute overview dashboard KPIs, trends, risk distribution, categories, and recent flagged calls."""
    base_filters = []
    if data_source != "all":
        base_filters.append(CallRecord.data_source == data_source)
    if days > 0:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        base_filters.append(CallRecord.call_timestamp >= cutoff)
    if search:
        like_pat = f"%{search.strip()}%"
        viol_match_subq = select(ViolationRecord.call_record_id).where(
            (ViolationRecord.category.ilike(like_pat))
            | (ViolationRecord.policy_code.ilike(like_pat))
            | (ViolationRecord.policy_name.ilike(like_pat))
        )
        base_filters.append(
            (CallRecord.call_id.ilike(like_pat))
            | (CallRecord.transcript_masked.ilike(like_pat))
            | (CallRecord.agent_id.ilike(like_pat))
            | (CallRecord.id.in_(viol_match_subq))
        )

    med_setting = db.get(SystemSetting, "medium_risk_threshold")
    high_setting = db.get(SystemSetting, "high_risk_threshold")
    med_thresh = float(med_setting.value) if med_setting else settings.medium_risk_threshold
    high_thresh = float(high_setting.value) if high_setting else settings.high_risk_threshold

    total_calls = db.scalar(select(func.count(CallRecord.id)).where(*base_filters)) or 0
    flagged_calls = (
        db.scalar(
            select(func.count(CallRecord.id)).where(*base_filters, CallRecord.status == "flagged")
        )
        or 0
    )
    compliant_calls = (
        db.scalar(
            select(func.count(CallRecord.id)).where(*base_filters, CallRecord.status == "compliant")
        )
        or 0
    )
    review_calls = (
        db.scalar(
            select(func.count(CallRecord.id)).where(
                *base_filters, CallRecord.status == "review_needed"
            )
        )
        or 0
    )
    avg_risk = db.scalar(select(func.avg(CallRecord.risk_score)).where(*base_filters)) or 0.0
    avg_latency = (
        db.scalar(select(func.avg(CallRecord.processing_time_ms)).where(*base_filters)) or 0.0
    )

    low_cnt = (
        db.scalar(
            select(func.count(CallRecord.id)).where(*base_filters, CallRecord.risk_score < med_thresh)
        )
        or 0
    )
    med_cnt = (
        db.scalar(
            select(func.count(CallRecord.id)).where(
                *base_filters, CallRecord.risk_score >= med_thresh, CallRecord.risk_score < high_thresh
            )
        )
        or 0
    )
    high_cnt = (
        db.scalar(
            select(func.count(CallRecord.id)).where(*base_filters, CallRecord.risk_score >= high_thresh)
        )
        or 0
    )

    # Trend grouped by call date
    call_rows = db.scalars(
        select(CallRecord).where(*base_filters).order_by(CallRecord.call_timestamp.asc())
    ).all()

    trend_map: dict[str, dict[str, Any]] = {}
    for c in call_rows:
        day_key = c.call_timestamp.strftime("%Y-%m-%d")
        bucket = trend_map.setdefault(
            day_key,
            {"date": day_key, "label": c.call_timestamp.strftime("%b %d"), "total": 0, "violations": 0, "risk_sum": 0.0},
        )
        bucket["total"] += 1
        if c.status == "flagged":
            bucket["violations"] += 1
        bucket["risk_sum"] += c.risk_score

    violation_trends = [
        {
            "date": b["date"],
            "label": b["label"],
            "violations": b["violations"],
            "total_calls": b["total"],
            "avg_risk_score": round(b["risk_sum"] / b["total"], 4) if b["total"] else 0.0,
        }
        for b in trend_map.values()
    ]

    # Violation categories (confirmed violations within filtered calls)
    call_id_subq = select(CallRecord.id).where(*base_filters)
    cat_rows = db.execute(
        select(ViolationRecord.category, func.count(ViolationRecord.id))
        .where(
            ViolationRecord.call_record_id.in_(call_id_subq),
            ViolationRecord.is_confirmed.is_(True),
        )
        .group_by(ViolationRecord.category)
    ).all()
    total_confirmed_violations = sum(cnt for _, cnt in cat_rows)
    violation_categories = sorted(
        [
            {
                "category": cat,
                "count": cnt,
                "percentage": round((cnt / total_confirmed_violations) * 100.0, 1)
                if total_confirmed_violations
                else 0.0,
            }
            for cat, cnt in cat_rows
        ],
        key=lambda x: x["count"],
        reverse=True,
    )

    # Recent calls (preferring flagged/recent first)
    recent_calls_rows = db.scalars(
        select(CallRecord)
        .where(*base_filters)
        .order_by(CallRecord.call_timestamp.desc(), CallRecord.id.desc())
        .limit(8)
    ).all()

    recent_calls = []
    for c in recent_calls_rows:
        audit = db.scalar(select(AuditRecord).where(AuditRecord.call_record_id == c.id))
        recent_calls.append(
            {
                "id": c.id,
                "call_id": c.call_id,
                "timestamp": c.call_timestamp.isoformat(),
                "violation_type": audit.primary_issue if audit else "None",
                "risk_score": round(c.risk_score, 4),
                "severity": c.severity,
                "status": c.status,
                "data_source": c.data_source,
            }
        )

    # Active alerts count & source breakdown
    unack_alerts = db.scalar(
        select(func.count(AlertRecord.id)).where(AlertRecord.acknowledged.is_(False))
    ) or 0
    synthetic_count = (
        db.scalar(select(func.count(CallRecord.id)).where(CallRecord.data_source == "synthetic"))
        or 0
    )
    production_count = (
        db.scalar(
            select(func.count(CallRecord.id)).where(CallRecord.data_source != "synthetic")
        )
        or 0
    )

    sla_setting = db.get(SystemSetting, "sla_latency_ms")
    sla_ms = float(sla_setting.value) if sla_setting else settings.sla_latency_ms

    return {
        "total_calls": total_calls,
        "policy_violations": flagged_calls,
        "compliant_calls": compliant_calls,
        "review_needed_calls": review_calls,
        "compliance_rate": round((compliant_calls / total_calls) * 100.0, 2) if total_calls else 100.0,
        "violation_rate": round((flagged_calls / total_calls) * 100.0, 2) if total_calls else 0.0,
        "avg_risk_score": round(float(avg_risk), 4),
        "avg_processing_ms": round(float(avg_latency), 2),
        "sla_latency_ms": sla_ms,
        "unacknowledged_alerts": unack_alerts,
        "synthetic_calls_count": synthetic_count,
        "production_calls_count": production_count,
        "risk_distribution": {
            "low": low_cnt,
            "medium": med_cnt,
            "high": high_cnt,
        },
        "violation_trends": violation_trends,
        "violation_categories": violation_categories,
        "recent_flagged_calls": recent_calls,
    }


def create_batch_job(
    db: Session,
    *,
    batch_id: str,
    filename: str,
    source_type: str,
    data_source: str,
    total_records: int,
) -> BatchJob:
    """Create a batch tracking record."""
    job = BatchJob(
        batch_id=batch_id,
        filename=filename,
        source_type=source_type,
        data_source=data_source,
        status="processing",
        total_records=total_records,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job

"""Single-conversation analysis and call inspection endpoints."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.schemas import AnalyzeRequest, AnalyzeResponse, PIIMatchOut, ViolationFindingOut
from src.config import settings
from src.database.models import AuditRecord, CallRecord, ViolationRecord
from src.database.session import get_db
from src.processing.pipeline import analyze_and_persist

router = APIRouter(prefix="/api", tags=["Analysis"])


@router.post("/analyze", response_model=AnalyzeResponse)
def analyze_transcript(payload: AnalyzeRequest, db: Session = Depends(get_db)) -> AnalyzeResponse:
    """Analyze a single voice-agent conversation transcript and persist audit trail."""
    result, _call_rec, created = analyze_and_persist(
        db,
        call_id=payload.call_id,
        transcript=payload.transcript,
        agent_id=payload.agent_id,
        channel=payload.channel,
        data_source=payload.data_source,
        call_timestamp=payload.call_timestamp,
        duration_seconds=payload.duration_seconds,
    )
    return AnalyzeResponse(
        call_id=result.call_id,
        agent_id=result.agent_id,
        channel=result.channel,
        data_source=result.data_source,
        policy_version=result.policy_version,
        risk_score=result.risk_score,
        severity=result.severity,
        status=result.status,
        masked_transcript=result.masked_transcript,
        confirmed_violations=[
            ViolationFindingOut(
                category=v.category,
                severity=v.severity,
                confidence=v.confidence,
                is_confirmed=v.is_confirmed,
                evidence_masked=v.evidence_masked,
                start_char=v.start_char,
                end_char=v.end_char,
                policy_code=v.policy_code,
                policy_name=v.policy_name,
                recommended_action=v.recommended_action,
                reason=v.reason,
            )
            for v in result.confirmed_violations
        ],
        uncertain_signals=[
            ViolationFindingOut(
                category=v.category,
                severity=v.severity,
                confidence=v.confidence,
                is_confirmed=v.is_confirmed,
                evidence_masked=v.evidence_masked,
                start_char=v.start_char,
                end_char=v.end_char,
                policy_code=v.policy_code,
                policy_name=v.policy_name,
                recommended_action=v.recommended_action,
                reason=v.reason,
            )
            for v in result.uncertain_signals
        ],
        pii_matches=[
            PIIMatchOut(
                pii_type=p.pii_type,
                value_masked=p.value_masked,
                start_char=p.start_char,
                end_char=p.end_char,
                confidence=p.confidence,
                is_confirmed=p.is_confirmed,
                severity=p.severity,
                validation_method=p.validation_method,
            )
            for p in result.pii_matches
        ],
        recommended_action=result.recommended_action,
        alert_required=result.alert_required,
        processing_time_ms=result.processing_time_ms,
        idempotent_hit=not created,
    )


@router.get("/calls")
def list_calls(
    data_source: str = Query(default="all"),
    status: str = Query(default="all"),
    severity: str = Query(default="all"),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List analyzed calls with filtering and pagination."""
    stmt = select(CallRecord)
    if data_source != "all":
        stmt = stmt.where(CallRecord.data_source == data_source)
    if status != "all":
        stmt = stmt.where(CallRecord.status == status)
    if severity != "all":
        stmt = stmt.where(CallRecord.severity == severity)
    if search:
        pat = f"%{search.strip()}%"
        stmt = stmt.where(
            (CallRecord.call_id.ilike(pat))
            | (CallRecord.transcript_masked.ilike(pat))
            | (CallRecord.agent_id.ilike(pat))
        )

    rows = db.scalars(
        stmt.order_by(CallRecord.call_timestamp.desc(), CallRecord.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()

    items = []
    for c in rows:
        audit = db.scalar(select(AuditRecord).where(AuditRecord.call_record_id == c.id))
        items.append(
            {
                "id": c.id,
                "call_id": c.call_id,
                "agent_id": c.agent_id,
                "channel": c.channel,
                "data_source": c.data_source,
                "timestamp": c.call_timestamp.isoformat(),
                "duration_seconds": c.duration_seconds,
                "processing_time_ms": c.processing_time_ms,
                "risk_score": round(c.risk_score, 4),
                "severity": c.severity,
                "status": c.status,
                "primary_issue": audit.primary_issue if audit else "None",
                "action_taken": audit.action_taken if audit else "No action required",
            }
        )
    return {"items": items, "count": len(items), "offset": offset, "limit": limit}


@router.get("/calls/{call_id}")
def get_call_detail(call_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Retrieve full masked transcript, highlighted violation spans, and audit info."""
    call = db.scalar(
        select(CallRecord)
        .where(CallRecord.call_id == call_id)
        .order_by(CallRecord.id.desc())
    )
    if call is None:
        raise HTTPException(status_code=404, detail=f"Call '{call_id}' not found")

    violations = db.scalars(
        select(ViolationRecord)
        .where(ViolationRecord.call_record_id == call.id)
        .order_by(ViolationRecord.evidence_start.asc())
    ).all()
    audit = db.scalar(select(AuditRecord).where(AuditRecord.call_record_id == call.id))

    return {
        "call_id": call.call_id,
        "agent_id": call.agent_id,
        "channel": call.channel,
        "data_source": call.data_source,
        "timestamp": call.call_timestamp.isoformat(),
        "duration_seconds": call.duration_seconds,
        "processing_time_ms": call.processing_time_ms,
        "risk_score": round(call.risk_score, 4),
        "severity": call.severity,
        "status": call.status,
        "policy_version": call.policy_version,
        "masked_transcript": call.transcript_masked,
        "action_taken": audit.action_taken if audit else "No action required",
        "confirmed_violations": [
            {
                "id": v.id,
                "category": v.category,
                "severity": v.severity,
                "confidence": v.confidence,
                "is_confirmed": v.is_confirmed,
                "evidence_masked": v.evidence_masked,
                "start_char": v.evidence_start,
                "end_char": v.evidence_end,
                "policy_code": v.policy_code,
                "policy_name": v.policy_name,
                "recommended_action": v.recommended_action,
            }
            for v in violations
            if v.is_confirmed
        ],
        "uncertain_signals": [
            {
                "id": v.id,
                "category": v.category,
                "severity": v.severity,
                "confidence": v.confidence,
                "is_confirmed": v.is_confirmed,
                "evidence_masked": v.evidence_masked,
                "start_char": v.evidence_start,
                "end_char": v.evidence_end,
                "policy_code": v.policy_code,
                "policy_name": v.policy_name,
                "recommended_action": v.recommended_action,
            }
            for v in violations
            if not v.is_confirmed
        ],
    }


@router.get("/samples")
def get_sample_calls() -> dict[str, Any]:
    """Return built-in sample conversations for quick interactive analysis."""
    sample_path = Path(settings.sample_data_path)
    if not sample_path.exists():
        return {"samples": []}
    with sample_path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict) and "calls" in data:
        data = data["calls"]
    return {"samples": data[:12] if isinstance(data, list) else []}

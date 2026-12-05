"""Overview metrics, compliance analytics reports, CSV export, audit logs, and alerts."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database.models import AlertRecord, AuditRecord, CallRecord
from src.database.repository import get_overview_metrics
from src.database.session import get_db
from src.engine.masker import mask_sensitive_text

router = APIRouter(prefix="/api", tags=["Reports & Audit"])


@router.get("/overview")
def overview_dashboard(
    days: int = Query(default=7, ge=0, le=365),
    data_source: str = Query(default="all"),
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return Overview KPIs, trends, risk distribution, violation categories, and recent calls."""
    return get_overview_metrics(db, days=days, data_source=data_source, search=search)


@router.get("/reports/analytics")
def reports_analytics(
    data_source: str = Query(default="all"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Compute compliance analytics, latency percentiles (P50/P95/P99), and trends."""
    metrics = get_overview_metrics(db, days=0, data_source=data_source)

    stmt = select(CallRecord.processing_time_ms)
    if data_source != "all":
        stmt = stmt.where(CallRecord.data_source == data_source)
    latencies = sorted(float(x) for x in db.scalars(stmt).all())
    n = len(latencies)
    p50 = latencies[int(0.50 * (n - 1))] if n else 0.0
    p95 = latencies[int(0.95 * (n - 1))] if n else 0.0
    p99 = latencies[int(0.99 * (n - 1))] if n else 0.0

    return {
        **metrics,
        "performance": {
            "sample_size": n,
            "avg_latency_ms": metrics["avg_processing_ms"],
            "p50_latency_ms": round(p50, 2),
            "p95_latency_ms": round(p95, 2),
            "p99_latency_ms": round(p99, 2),
            "sla_target_ms": metrics["sla_latency_ms"],
            "within_sla": (p95 <= metrics["sla_latency_ms"]) if n else True,
        },
    }


@router.get("/reports/export.csv")
def export_compliance_report_csv(
    data_source: str = Query(default="all"),
    severity: str = Query(default="all"),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export compliance audit report as CSV with guaranteed PII masking (Invariant 2)."""
    stmt = select(AuditRecord).order_by(AuditRecord.id.desc())
    if data_source != "all":
        stmt = stmt.where(AuditRecord.data_source == data_source)
    if severity != "all":
        stmt = stmt.where(AuditRecord.severity == severity)

    audits = db.scalars(stmt).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "audit_id",
            "call_id",
            "timestamp",
            "primary_issue",
            "severity",
            "risk_score",
            "data_source",
            "supporting_evidence_masked",
            "action_taken",
            "policy_version",
        ]
    )
    for a in audits:
        writer.writerow(
            [
                a.id,
                a.call_id,
                a.created_at.isoformat(),
                a.primary_issue,
                a.severity,
                round(a.risk_score, 4),
                a.data_source,
                mask_sensitive_text(a.supporting_evidence),
                mask_sensitive_text(a.action_taken),
                a.policy_version,
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="voiceguard_compliance_report.csv"'},
    )


@router.get("/audit-logs")
def list_audit_logs(
    severity: str = Query(default="all"),
    data_source: str = Query(default="all"),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Searchable and filterable immutable audit logs."""
    stmt = select(AuditRecord)
    if severity != "all":
        stmt = stmt.where(AuditRecord.severity == severity)
    if data_source != "all":
        stmt = stmt.where(AuditRecord.data_source == data_source)
    if search:
        pat = f"%{search.strip()}%"
        stmt = stmt.where(
            (AuditRecord.call_id.ilike(pat))
            | (AuditRecord.primary_issue.ilike(pat))
            | (AuditRecord.supporting_evidence.ilike(pat))
        )

    rows = db.scalars(
        stmt.order_by(AuditRecord.id.desc()).offset(offset).limit(limit)
    ).all()

    items = []
    for a in rows:
        try:
            issues = json.loads(a.detected_issues_json)
        except json.JSONDecodeError:
            issues = []
        items.append(
            {
                "id": a.id,
                "call_id": a.call_id,
                "timestamp": a.created_at.isoformat(),
                "primary_issue": a.primary_issue,
                "detected_issues": issues,
                "severity": a.severity,
                "risk_score": round(a.risk_score, 4),
                "supporting_evidence": mask_sensitive_text(a.supporting_evidence),
                "action_taken": a.action_taken,
                "data_source": a.data_source,
                "policy_version": a.policy_version,
            }
        )
    return {"items": items, "count": len(items), "offset": offset, "limit": limit}


@router.get("/alerts")
def list_alerts(
    acknowledged: str = Query(default="all"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List high-severity compliance alerts."""
    stmt = select(AlertRecord).order_by(AlertRecord.id.desc())
    if acknowledged == "false":
        stmt = stmt.where(AlertRecord.acknowledged.is_(False))
    elif acknowledged == "true":
        stmt = stmt.where(AlertRecord.acknowledged.is_(True))
    rows = db.scalars(stmt.limit(100)).all()
    return {
        "alerts": [
            {
                "id": al.id,
                "call_id": al.call_id,
                "severity": al.severity,
                "category": al.category,
                "message": mask_sensitive_text(al.message),
                "acknowledged": al.acknowledged,
                "created_at": al.created_at.isoformat(),
            }
            for al in rows
        ]
    }


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(alert_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Acknowledge a compliance alert."""
    alert = db.get(AlertRecord, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.acknowledged = True
    db.commit()
    return {"id": alert.id, "acknowledged": True}

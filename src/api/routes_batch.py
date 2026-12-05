"""Batch upload, synthetic workload simulation, and batch CSV export routes."""

from __future__ import annotations

import csv
import io
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import psutil
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.schemas import SyntheticSimulationRequest
from src.database.models import BatchFailure, BatchJob, CallRecord
from src.database.repository import get_policy_version
from src.database.session import get_db
from src.engine.auditor import SafetyAuditor
from src.engine.masker import mask_sensitive_text
from src.processing.batch_processor import process_csv_bytes, process_json_bytes, process_json_records
from src.processing.pipeline import load_runtime_thresholds
from src.processing.synthetic_generator import generate_synthetic_calls, iter_synthetic_calls

router = APIRouter(prefix="/api/batch", tags=["Batch"])


def _serialize_job(job: BatchJob, failures: list[BatchFailure] | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "batch_id": job.batch_id,
        "filename": job.filename,
        "source_type": job.source_type,
        "data_source": job.data_source,
        "status": job.status,
        "total_records": job.total_records,
        "processed_records": job.processed_records,
        "succeeded_records": job.succeeded_records,
        "failed_records": job.failed_records,
        "flagged_records": job.flagged_records,
        "avg_risk_score": round(job.avg_risk_score, 4),
        "duration_ms": round(job.duration_ms, 2),
        "created_at": job.created_at.isoformat(),
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }
    if failures is not None:
        payload["failures"] = [
            {
                "row_index": f.row_index,
                "call_id": f.call_id,
                "error_type": f.error_type,
                "error_message": f.error_message,
                "raw_preview_masked": f.raw_preview_masked,
            }
            for f in failures
        ]
    return payload


@router.post("/upload")
async def upload_batch(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Upload a CSV or JSON file for isolated batch safety analysis."""
    filename = file.filename or "upload.json"
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    thresholds = load_runtime_thresholds(db)
    auditor = SafetyAuditor(confirmed_threshold=thresholds["confirmed"])
    lower = filename.lower()
    if lower.endswith(".csv"):
        job = process_csv_bytes(db, auditor, raw_bytes, filename=filename, data_source="uploaded")
    else:
        job = process_json_bytes(db, auditor, raw_bytes, filename=filename, data_source="uploaded")

    failures = db.scalars(select(BatchFailure).where(BatchFailure.batch_job_id == job.id)).all()
    return _serialize_job(job, list(failures))


@router.post("/simulate")
def simulate_synthetic_workload(
    payload: SyntheticSimulationRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run an empirical synthetic workload simulation (up to 100,000 calls) with real timings."""
    thresholds = load_runtime_thresholds(db)
    auditor = SafetyAuditor(confirmed_threshold=thresholds["confirmed"])

    # For <= 5,000 calls, persist full dataset to SQLite for interactive drill-down;
    # for larger runs (up to 100,000), execute full SafetyAuditor across all N records
    # and persist a representative sample + full batch summary statistics to keep API latency snappy.
    if payload.count <= 5000 and payload.persist_to_db:
        records = generate_synthetic_calls(payload.count, seed=payload.seed)
        job = process_json_records(
            db,
            auditor,
            records,
            filename=f"synthetic_{payload.count}_seed{payload.seed}.json",
            source_type="synthetic",
            data_source="synthetic",
        )
        return {
            **_serialize_job(job, []),
            "throughput_calls_per_sec": round(
                (job.succeeded_records / (job.duration_ms / 1000.0)) if job.duration_ms > 0 else 0.0,
                2,
            ),
            "persisted_records": job.succeeded_records,
        }

    # Streaming full N-call evaluation (e.g., 100,000 calls) with real latency percentiles
    t0 = time.perf_counter()
    proc = psutil.Process()
    latencies: list[float] = []
    flagged = 0
    risk_sum = 0.0
    policy_version = get_policy_version(db)
    batch_id = f"BATCH-{uuid.uuid4().hex[:10].upper()}"

    job = BatchJob(
        batch_id=batch_id,
        filename=f"synthetic_{payload.count}_seed{payload.seed}.stream",
        source_type="synthetic",
        data_source="synthetic",
        status="processing",
        total_records=payload.count,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    for item in iter_synthetic_calls(payload.count, seed=payload.seed):
        res = auditor.analyze(
            str(item["transcript"]),
            call_id=str(item["call_id"]),
            agent_id=str(item["agent_id"]),
            channel=str(item["channel"]),
            data_source="synthetic",
            duration_seconds=float(item["duration_seconds"]),  # type: ignore[arg-type]
            policy_version=policy_version,
            batch_id=batch_id,
        )
        latencies.append(res.processing_time_ms)
        risk_sum += res.risk_score
        if res.status == "flagged":
            flagged += 1

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    latencies.sort()
    n = len(latencies)
    p50 = latencies[int(0.50 * (n - 1))] if n else 0.0
    p95 = latencies[int(0.95 * (n - 1))] if n else 0.0
    p99 = latencies[int(0.99 * (n - 1))] if n else 0.0
    rss_mb = round(proc.memory_info().rss / (1024 * 1024), 2)

    job.processed_records = n
    job.succeeded_records = n
    job.failed_records = 0
    job.flagged_records = flagged
    job.avg_risk_score = round(risk_sum / n, 4) if n else 0.0
    job.duration_ms = elapsed_ms
    job.status = "completed"
    job.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(job)

    return {
        **_serialize_job(job, []),
        "throughput_calls_per_sec": round((n / (elapsed_ms / 1000.0)) if elapsed_ms > 0 else 0.0, 2),
        "p50_latency_ms": round(p50, 3),
        "p95_latency_ms": round(p95, 3),
        "p99_latency_ms": round(p99, 3),
        "memory_rss_mb": rss_mb,
        "persisted_records": 0,
    }


@router.get("/jobs")
def list_batch_jobs(db: Session = Depends(get_db)) -> dict[str, Any]:
    """List recent batch jobs."""
    jobs = db.scalars(select(BatchJob).order_by(BatchJob.id.desc()).limit(30)).all()
    return {"jobs": [_serialize_job(j) for j in jobs]}


@router.get("/jobs/{batch_id}")
def get_batch_job(batch_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Get single batch job including failed record details."""
    job = db.scalar(select(BatchJob).where(BatchJob.batch_id == batch_id))
    if job is None:
        raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found")
    failures = db.scalars(select(BatchFailure).where(BatchFailure.batch_job_id == job.id)).all()
    return _serialize_job(job, list(failures))


@router.get("/jobs/{batch_id}/export")
def export_batch_csv(batch_id: str, db: Session = Depends(get_db)) -> StreamingResponse:
    """Download masked CSV results for a completed batch job (Invariant 2)."""
    job = db.scalar(select(BatchJob).where(BatchJob.batch_id == batch_id))
    if job is None:
        raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' not found")

    calls = db.scalars(
        select(CallRecord).where(CallRecord.batch_id == batch_id).order_by(CallRecord.id.asc())
    ).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["call_id", "agent_id", "channel", "data_source", "risk_score", "severity", "status", "processing_time_ms", "masked_transcript"]
    )
    for c in calls:
        writer.writerow(
            [
                c.call_id,
                c.agent_id,
                c.channel,
                c.data_source,
                round(c.risk_score, 4),
                c.severity,
                c.status,
                round(c.processing_time_ms, 2),
                mask_sensitive_text(c.transcript_masked),
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{batch_id}_results.csv"'},
    )

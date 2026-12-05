"""Fault-isolated, concurrent batch processor for CSV and JSON call datasets."""

from __future__ import annotations

import csv
import io
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.config import settings
from src.database.models import BatchFailure, BatchJob, PolicyRule
from src.database.repository import create_batch_job, get_policy_version, persist_analysis_result
from src.engine.auditor import SafetyAuditor
from src.engine.masker import mask_sensitive_text
from src.engine.policy_engine import PolicySpec, policy_specs_from_orm
from src.engine.types import AnalysisResult, DataSource


def _parse_timestamp(raw_ts: Any) -> datetime:
    if raw_ts is None or raw_ts == "":
        return datetime.now(timezone.utc)
    if isinstance(raw_ts, datetime):
        return raw_ts if raw_ts.tzinfo else raw_ts.replace(tzinfo=timezone.utc)
    if isinstance(raw_ts, str):
        cleaned = raw_ts.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    raise ValueError(f"Unsupported timestamp format: {raw_ts!r}")


def _validate_row(row_index: int, raw_row: Any, default_source: DataSource) -> dict[str, Any]:
    if not isinstance(raw_row, dict):
        raise ValueError(f"Row {row_index} must be a JSON object/dict, got {type(raw_row).__name__}")

    call_id = raw_row.get("call_id")
    if not isinstance(call_id, str) or not call_id.strip():
        raise ValueError("Missing or empty 'call_id'")

    transcript = raw_row.get("transcript")
    if transcript is None or not isinstance(transcript, str):
        raise ValueError("Missing or non-string 'transcript'")
    if not transcript.strip():
        raise ValueError("Empty 'transcript'")

    agent_id = str(raw_row.get("agent_id") or "voice-agent-01").strip() or "voice-agent-01"
    channel = str(raw_row.get("channel") or "inbound_voice").strip() or "inbound_voice"
    raw_source = str(raw_row.get("data_source") or default_source).strip().lower()
    data_source: DataSource = (
        raw_source if raw_source in {"production", "uploaded", "synthetic"} else default_source
    )  # type: ignore[assignment]

    raw_dur = raw_row.get("duration_seconds", 0.0)
    try:
        duration_seconds = max(0.0, float(raw_dur if raw_dur not in (None, "") else 0.0))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid 'duration_seconds': {raw_dur!r}") from exc

    call_ts = _parse_timestamp(raw_row.get("timestamp") or raw_row.get("call_timestamp"))

    return {
        "call_id": call_id.strip()[:128],
        "transcript": transcript,
        "agent_id": agent_id[:128],
        "channel": channel[:64],
        "data_source": data_source,
        "duration_seconds": duration_seconds,
        "call_timestamp": call_ts,
    }


def _safe_preview(raw_row: Any) -> str:
    try:
        serialized = json.dumps(raw_row, default=str) if isinstance(raw_row, dict) else str(raw_row)
    except Exception:
        serialized = repr(raw_row)
    return mask_sensitive_text(serialized[:220])[:160]


def process_json_records(
    db: Session,
    auditor: SafetyAuditor,
    records: list[Any],
    *,
    filename: str = "batch.json",
    source_type: str = "json",
    data_source: DataSource = "uploaded",
    workers: int | None = None,
) -> BatchJob:
    """Process an in-memory list of raw call records with per-row error isolation."""
    t0 = time.perf_counter()
    batch_id = f"BATCH-{uuid.uuid4().hex[:10].upper()}"
    job = create_batch_job(
        db,
        batch_id=batch_id,
        filename=filename,
        source_type=source_type,
        data_source=data_source,
        total_records=len(records),
    )

    orm_rules = db.scalars(select(PolicyRule)).all()
    specs: list[PolicySpec] | None = policy_specs_from_orm(orm_rules) if orm_rules else None
    policy_version = get_policy_version(db)

    valid_items: list[tuple[int, dict[str, Any]]] = []
    failures: list[BatchFailure] = []

    for idx, raw_row in enumerate(records):
        try:
            validated = _validate_row(idx, raw_row, data_source)
            valid_items.append((idx, validated))
        except Exception as exc:
            raw_call_id = raw_row.get("call_id") if isinstance(raw_row, dict) else None
            failures.append(
                BatchFailure(
                    batch_job_id=job.id,
                    row_index=idx,
                    call_id=str(raw_call_id)[:128] if raw_call_id else None,
                    error_type=type(exc).__name__,
                    error_message=str(exc),
                    raw_preview_masked=_safe_preview(raw_row),
                )
            )

    def _analyze_one(item: tuple[int, dict[str, Any]]) -> tuple[int, dict[str, Any], AnalysisResult | None, Exception | None]:
        idx, payload = item
        try:
            res = auditor.analyze(
                payload["transcript"],
                call_id=payload["call_id"],
                agent_id=payload["agent_id"],
                channel=payload["channel"],
                data_source=payload["data_source"],
                call_timestamp=payload["call_timestamp"],
                duration_seconds=payload["duration_seconds"],
                policy_version=policy_version,
                policies=specs,
                batch_id=batch_id,
            )
            return idx, payload, res, None
        except Exception as exc:
            return idx, payload, None, exc

    worker_count = workers if workers is not None else settings.batch_workers
    analyzed: list[tuple[int, dict[str, Any], AnalysisResult | None, Exception | None]]
    if worker_count > 1 and len(valid_items) >= 32:
        with ThreadPoolExecutor(max_workers=worker_count) as pool:
            analyzed = list(pool.map(_analyze_one, valid_items))
    else:
        analyzed = [_analyze_one(item) for item in valid_items]

    succeeded = 0
    flagged = 0
    risk_sum = 0.0

    for idx, payload, res, err in analyzed:
        if err is not None or res is None:
            failures.append(
                BatchFailure(
                    batch_job_id=job.id,
                    row_index=idx,
                    call_id=payload.get("call_id"),
                    error_type=type(err).__name__ if err else "AnalysisError",
                    error_message=str(err or "Unknown analysis error"),
                    raw_preview_masked=_safe_preview(payload),
                )
            )
            continue

        persist_analysis_result(db, res, commit=False)
        succeeded += 1
        risk_sum += res.risk_score
        if res.status == "flagged":
            flagged += 1
        if succeeded % 250 == 0:
            db.flush()

    for fail in failures:
        db.add(fail)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    failed_count = len(failures)
    job.processed_records = len(records)
    job.succeeded_records = succeeded
    job.failed_records = failed_count
    job.flagged_records = flagged
    job.avg_risk_score = round(risk_sum / succeeded, 4) if succeeded else 0.0
    job.duration_ms = elapsed_ms
    job.completed_at = datetime.now(timezone.utc)
    if failed_count == 0:
        job.status = "completed"
    elif succeeded > 0:
        job.status = "completed_with_errors"
    else:
        job.status = "failed"

    db.commit()
    db.refresh(job)
    return job


def process_json_bytes(
    db: Session,
    auditor: SafetyAuditor,
    raw_bytes: bytes,
    *,
    filename: str = "upload.json",
    data_source: DataSource = "uploaded",
) -> BatchJob:
    """Parse uploaded JSON payload (array or {"calls": [...]}) and process safely."""
    try:
        decoded = raw_bytes.decode("utf-8")
        payload = json.loads(decoded)
    except Exception as exc:
        batch_id = f"BATCH-{uuid.uuid4().hex[:10].upper()}"
        job = create_batch_job(
            db,
            batch_id=batch_id,
            filename=filename,
            source_type="json",
            data_source=data_source,
            total_records=1,
        )
        db.add(
            BatchFailure(
                batch_job_id=job.id,
                row_index=0,
                call_id=None,
                error_type=type(exc).__name__,
                error_message=f"Malformed JSON file: {exc}",
                raw_preview_masked="[MALFORMED_JSON_PAYLOAD]",
            )
        )
        job.processed_records = 1
        job.failed_records = 1
        job.status = "failed"
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(job)
        return job

    if isinstance(payload, dict) and isinstance(payload.get("calls"), list):
        records = payload["calls"]
    elif isinstance(payload, list):
        records = payload
    else:
        records = [payload]

    return process_json_records(
        db,
        auditor,
        records,
        filename=filename,
        source_type="json",
        data_source=data_source,
    )


def process_csv_bytes(
    db: Session,
    auditor: SafetyAuditor,
    raw_bytes: bytes,
    *,
    filename: str = "upload.csv",
    data_source: DataSource = "uploaded",
) -> BatchJob:
    """Parse uploaded CSV payload and process each row safely."""
    try:
        decoded = raw_bytes.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(decoded))
        if reader.fieldnames is None:
            raise ValueError("CSV file has no header row")
        records: list[Any] = [dict(row) for row in reader]
    except Exception as exc:
        batch_id = f"BATCH-{uuid.uuid4().hex[:10].upper()}"
        job = create_batch_job(
            db,
            batch_id=batch_id,
            filename=filename,
            source_type="csv",
            data_source=data_source,
            total_records=1,
        )
        db.add(
            BatchFailure(
                batch_job_id=job.id,
                row_index=0,
                call_id=None,
                error_type=type(exc).__name__,
                error_message=f"Malformed CSV file: {exc}",
                raw_preview_masked="[MALFORMED_CSV_PAYLOAD]",
            )
        )
        job.processed_records = 1
        job.failed_records = 1
        job.status = "failed"
        job.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(job)
        return job

    return process_json_records(
        db,
        auditor,
        records,
        filename=filename,
        source_type="csv",
        data_source=data_source,
    )

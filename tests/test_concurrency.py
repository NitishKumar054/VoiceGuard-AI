"""Concurrency and SQLite WAL integrity tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import func, select

from src.database.models import AlertRecord, AuditRecord, CallRecord
from src.database.repository import persist_analysis_result
from src.engine.auditor import SafetyAuditor


def test_concurrent_identical_and_distinct_writes(db_factory):
    auditor = SafetyAuditor()

    # 1. 12 threads racing on the exact same call_id & transcript
    shared_res = auditor.analyze(
        "Agent: 100% guaranteed approval and skip KYC immediately!",
        call_id="CONC-SHARED-1",
    )

    def _write_shared(_: int) -> bool:
        with db_factory() as s:
            _, _, created = persist_analysis_result(s, shared_res)
            return created

    with ThreadPoolExecutor(max_workers=12) as pool:
        created_flags = list(pool.map(_write_shared, range(12)))

    assert created_flags.count(True) == 1
    with db_factory() as s:
        assert s.scalar(select(func.count(AuditRecord.id)).where(AuditRecord.call_id == "CONC-SHARED-1")) == 1
        assert s.scalar(select(func.count(AlertRecord.id)).where(AlertRecord.call_id == "CONC-SHARED-1")) == 1

    # 2. 40 concurrent distinct calls across 8 threads
    def _write_distinct(idx: int) -> str:
        res = auditor.analyze(
            f"Agent: Call {idx} confirmed. "
            + ("My SSN is 123-45-6789." if idx % 2 == 0 else "Standard EMI inquiry completed."),
            call_id=f"CONC-DIST-{idx:03d}",
        )
        with db_factory() as s:
            persist_analysis_result(s, res)
            return res.call_id

    with ThreadPoolExecutor(max_workers=8) as pool:
        written_ids = list(pool.map(_write_distinct, range(40)))

    assert len(written_ids) == 40
    with db_factory() as s:
        distinct_calls = s.scalar(
            select(func.count(CallRecord.id)).where(CallRecord.call_id.like("CONC-DIST-%"))
        )
        distinct_audits = s.scalar(
            select(func.count(AuditRecord.id)).where(AuditRecord.call_id.like("CONC-DIST-%"))
        )
        assert distinct_calls == 40
        assert distinct_audits == 40

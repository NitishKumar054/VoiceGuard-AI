"""Empirical 100,000-call performance, DB consistency, concurrency, and invariant benchmark."""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import tempfile
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psutil
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

# Ensure project root is importable when run directly
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.database.models import AlertRecord, AuditRecord, BatchFailure, CallRecord
from src.database.repository import persist_analysis_result, seed_defaults
from src.database.session import Base, create_db_engine
from src.engine.auditor import SafetyAuditor
from src.engine.invariants import run_all_invariant_verifications
from src.processing.batch_processor import process_json_records
from src.processing.synthetic_generator import generate_synthetic_calls, iter_synthetic_calls


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(round((pct / 100.0) * (len(sorted_vals) - 1)))))
    return sorted_vals[idx]


def _get_peak_rss_mb(proc: psutil.Process) -> float:
    mem = proc.memory_info()
    peak_bytes = getattr(mem, "peak_wset", None)
    if peak_bytes is None:
        peak_bytes = mem.rss
    return round(peak_bytes / (1024 * 1024), 2)


def run_engine_benchmark(count: int = 100_000, seed: int = 42) -> dict[str, object]:
    """Measure sequential SafetyAuditor throughput, latency percentiles, and peak memory on `count` calls."""
    auditor = SafetyAuditor()
    proc = psutil.Process(os.getpid())

    records = generate_synthetic_calls(count, seed=seed)
    rss_before_mb = proc.memory_info().rss / (1024 * 1024)

    latencies_ms: list[float] = []
    flagged = 0
    review_needed = 0
    compliant = 0
    failed = 0

    t0 = time.perf_counter()
    for item in records:
        try:
            res = auditor.analyze(
                str(item["transcript"]),
                call_id=str(item["call_id"]),
                agent_id=str(item["agent_id"]),
                channel=str(item["channel"]),
                data_source="synthetic",
                duration_seconds=float(item["duration_seconds"]),  # type: ignore[arg-type]
            )
            latencies_ms.append(res.processing_time_ms)
            if res.status == "flagged":
                flagged += 1
            elif res.status == "review_needed":
                review_needed += 1
            else:
                compliant += 1
        except Exception:
            failed += 1
    total_sec = time.perf_counter() - t0

    # Separate 5,000-call tracemalloc pass so allocation hooks do not skew latency timings
    tracemalloc.start()
    for item in records[:5000]:
        auditor.analyze(
            str(item["transcript"]),
            call_id=str(item["call_id"]),
            agent_id=str(item["agent_id"]),
            channel=str(item["channel"]),
            data_source="synthetic",
        )
    _curr_traced, peak_traced_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    rss_after_mb = proc.memory_info().rss / (1024 * 1024)
    peak_rss_mb = _get_peak_rss_mb(proc)

    latencies_ms.sort()
    return {
        "mode": "engine_sequential_100k",
        "total_calls": count,
        "succeeded_calls": count - failed,
        "failed_calls": failed,
        "failed_rate_pct": round((failed / count) * 100.0, 4) if count else 0.0,
        "flagged_calls": flagged,
        "review_needed_calls": review_needed,
        "compliant_calls": compliant,
        "total_time_sec": round(total_sec, 3),
        "calls_per_sec": round(count / total_sec, 2) if total_sec > 0 else 0.0,
        "avg_latency_ms": round(statistics.fmean(latencies_ms), 4) if latencies_ms else 0.0,
        "p50_latency_ms": round(_percentile(latencies_ms, 50), 4),
        "p95_latency_ms": round(_percentile(latencies_ms, 95), 4),
        "p99_latency_ms": round(_percentile(latencies_ms, 99), 4),
        "rss_before_mb": round(rss_before_mb, 2),
        "rss_after_mb": round(rss_after_mb, 2),
        "rss_delta_mb": round(max(0.0, rss_after_mb - rss_before_mb), 2),
        "peak_rss_mb": peak_rss_mb,
        "peak_traced_python_mb": round(peak_traced_bytes / (1024 * 1024), 2),
    }


def run_concurrent_engine_benchmark(count: int = 100_000, workers: int = 4, seed: int = 42) -> dict[str, object]:
    """Measure multi-threaded SafetyAuditor throughput on `count` synthetic calls."""
    auditor = SafetyAuditor()
    records = generate_synthetic_calls(count, seed=seed)
    chunk_size = max(1, count // workers)
    chunks = [records[i : i + chunk_size] for i in range(0, len(records), chunk_size)]

    def _run_chunk(batch: list[dict[str, object]]) -> tuple[int, int]:
        ok = 0
        fl = 0
        for item in batch:
            res = auditor.analyze(
                str(item["transcript"]),
                call_id=str(item["call_id"]),
                agent_id=str(item["agent_id"]),
                channel=str(item["channel"]),
                data_source="synthetic",
            )
            ok += 1
            if res.status == "flagged":
                fl += 1
        return ok, fl

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        outputs = list(pool.map(_run_chunk, chunks))
    total_sec = time.perf_counter() - t0
    total_ok = sum(o[0] for o in outputs)
    total_flagged = sum(o[1] for o in outputs)

    return {
        "mode": f"engine_threaded_{workers}w",
        "workers": workers,
        "total_calls": total_ok,
        "flagged_calls": total_flagged,
        "total_time_sec": round(total_sec, 3),
        "calls_per_sec": round(total_ok / total_sec, 2) if total_sec > 0 else 0.0,
    }


def run_db_batch_and_concurrency_benchmark(
    count: int = 10_000,
    bad_rows: int = 200,
    seed: int = 42,
) -> dict[str, object]:
    """Measure SQLite WAL batch persistence, verify audit completeness, and test concurrent/duplicate writes."""
    auditor = SafetyAuditor()
    valid_records = list(iter_synthetic_calls(count, seed=seed))
    mixed_records: list[object] = []
    inject_every = max(1, count // max(1, bad_rows))
    bad_injected = 0
    for idx, rec in enumerate(valid_records):
        mixed_records.append(rec)
        if bad_injected < bad_rows and (idx + 1) % inject_every == 0:
            mixed_records.append({"call_id": "", "transcript": None})
            bad_injected += 1

    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "bench_wal.db"
        engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
        Base.metadata.create_all(bind=engine)
        LocalSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

        with LocalSession() as db:
            seed_defaults(db)
            job = process_json_records(
                db,
                auditor,
                mixed_records,
                filename="bench_10k_mixed.json",
                data_source="synthetic",
                workers=4,
            )

            # Verify DB consistency & audit record completeness
            calls_in_db = db.scalar(select(func.count(CallRecord.id))) or 0
            audits_in_db = db.scalar(select(func.count(AuditRecord.id))) or 0
            failures_in_db = db.scalar(select(func.count(BatchFailure.id))) or 0
            high_crit_flagged = (
                db.scalar(
                    select(func.count(CallRecord.id)).where(
                        CallRecord.status == "flagged",
                        CallRecord.severity.in_(["high", "critical"]),
                    )
                )
                or 0
            )
            alerts_in_db = db.scalar(select(func.count(AlertRecord.id))) or 0

            # Duplicate replay check (100 already-processed records replayed)
            duplicate_inserts = 0
            for rec in valid_records[:100]:
                res = auditor.analyze(
                    str(rec["transcript"]),
                    call_id=str(rec["call_id"]),
                    agent_id=str(rec["agent_id"]),
                    channel=str(rec["channel"]),
                    data_source="synthetic",
                )
                _, _, created = persist_analysis_result(db, res)
                if created:
                    duplicate_inserts += 1

        # Concurrent duplicate + distinct stress test (8 threads)
        shared_res = auditor.analyze(
            "Agent: Guaranteed loan approval and skip KYC immediately!",
            call_id="BENCH-CONC-SHARED",
            data_source="synthetic",
        )

        def _race_worker(tid: int) -> tuple[bool, int]:
            with LocalSession() as s:
                _, _, created_shared = persist_analysis_result(s, shared_res)
                created_dist = 0
                for j in range(10):
                    dres = auditor.analyze(
                        f"Agent: Inquiry {tid}-{j} resolved cleanly.",
                        call_id=f"BENCH-CONC-{tid}-{j}",
                        data_source="synthetic",
                    )
                    _, _, cd = persist_analysis_result(s, dres)
                    if cd:
                        created_dist += 1
                return created_shared, created_dist

        with ThreadPoolExecutor(max_workers=8) as pool:
            race_results = list(pool.map(_race_worker, range(8)))

        with LocalSession() as db:
            final_calls = db.scalar(select(func.count(CallRecord.id))) or 0
            final_audits = db.scalar(select(func.count(AuditRecord.id))) or 0
            shared_audits = (
                db.scalar(
                    select(func.count(AuditRecord.id)).where(
                        AuditRecord.call_id == "BENCH-CONC-SHARED"
                    )
                )
                or 0
            )

        db_consistent = (
            calls_in_db == count
            and audits_in_db == count
            and failures_in_db == bad_rows
            and alerts_in_db == high_crit_flagged
            and duplicate_inserts == 0
            and shared_audits == 1
            and final_calls == count + 1 + 80
            and final_audits == final_calls
        )
        engine.dispose()

        return {
            "mode": "end_to_end_sqlite_wal_batch",
            "total_submitted": job.total_records,
            "succeeded_persisted": job.succeeded_records,
            "failed_isolated": job.failed_records,
            "failed_rate_pct": round((job.failed_records / job.total_records) * 100.0, 2),
            "flagged_calls": job.flagged_records,
            "total_time_sec": round(job.duration_ms / 1000.0, 3),
            "calls_per_sec": round(job.total_records / (job.duration_ms / 1000.0), 2),
            "db_consistency_checks": {
                "calls_in_db_after_batch": calls_in_db,
                "audits_in_db_after_batch": audits_in_db,
                "failures_logged": failures_in_db,
                "high_critical_calls": high_crit_flagged,
                "alerts_generated": alerts_in_db,
                "duplicate_replay_inserts": duplicate_inserts,
                "concurrent_shared_inserts": sum(1 for s, _ in race_results if s),
                "concurrent_distinct_inserts": sum(d for _, d in race_results),
                "final_calls_equals_audits": final_calls == final_audits,
                "all_consistent": db_consistent,
            },
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="VoiceGuard AI 100k Synthetic Benchmark")
    parser.add_argument("--count", type=int, default=100_000, help="Number of synthetic calls")
    parser.add_argument("--db-count", type=int, default=10_000, help="Records for end-to-end SQLite batch test")
    parser.add_argument("--workers", type=int, default=4, help="Thread count for concurrent engine run")
    parser.add_argument("--out", type=str, default=str(ROOT_DIR / "benchmarks" / "latest_results.json"))
    args = parser.parse_args()

    env_info = {
        "python_version": platform.python_version(),
        "os": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(),
        "cpu_logical_cores": os.cpu_count(),
        "ram_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
    }

    print("Running 100,000-call sequential Safety Engine benchmark...")
    seq = run_engine_benchmark(count=args.count)
    print("Running 100,000-call multi-threaded Safety Engine benchmark...")
    conc = run_concurrent_engine_benchmark(count=args.count, workers=args.workers)
    print("Running SQLite WAL batch persistence, concurrency & audit consistency benchmark...")
    db_bench = run_db_batch_and_concurrency_benchmark(count=args.db_count)
    print("Running all 10 system invariant verifications...")
    invariants = run_all_invariant_verifications()

    report = {
        "environment": env_info,
        "assumptions": {
            "dataset": "Deterministic seeded synthetic dialogues (seed=42; 86% compliant, 14% mixed violations/review)",
            "engine_mode": "Deterministic inline-turn normalizer + regex/Luhn/Verhoeff PII + negation-aware policy scanner",
            "storage": "SQLite WAL mode (synchronous=NORMAL, foreign_keys=ON, busy_timeout=10000, batch flush every 250 rows)",
        },
        "benchmarks": {
            "sequential_engine": seq,
            "concurrent_engine": conc,
            "sqlite_wal_batch": db_bench,
        },
        "invariants": {
            "passed_count": sum(1 for r in invariants if r["passed"]),
            "total_count": len(invariants),
            "all_passed": all(r["passed"] for r in invariants),
            "results": invariants,
        },
    }

    out_path = Path(args.out)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

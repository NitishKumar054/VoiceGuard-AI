# VoiceGuard AI Benchmark Methodology

This document defines the reproducible benchmark protocol executed by `benchmarks/benchmark.py` and recorded in `benchmarks/latest_results.json`.

## 1. Reproducible Execution Command
```bash
.venv/Scripts/python.exe benchmarks/benchmark.py --count 100000 --db-count 10000 --workers 4
```

## 2. Synthetic Workload Specification
- **Generator**: `src/processing/synthetic_generator.py` (`iter_synthetic_calls`, fixed `seed=42`).
- **Traffic Mix**:
  - `86.0%` compliant inquiries and compliant agent refusals
  - `5.5%` PII disclosures (Aadhaar, PAN, Luhn-valid payment cards, CVV/OTP, SSN, bank account/IFSC, email)
  - `3.5%` unauthorized financial promises
  - `2.0%` misleading regulatory claims and cross-turn fee contradictions
  - `1.4%` policy/KYC bypass attempts
  - `0.8%` confidential secret/internal cutoff disclosures
  - `0.8%` uncertain soft-hedging statements (routed to `review_needed`)
- **Provenance Tagging**: All benchmark records carry `data_source="synthetic"` and `SYN-XXXXXX` identifiers.

## 3. Measurement Methodology
1. **100,000-Call Sequential Engine Benchmark**:
   - Materializes 100,000 synthetic calls prior to timing so generator overhead is excluded from safety audit timing.
   - Measures uninstrumented wall-clock duration via `time.perf_counter()`, per-call processing latency distribution (`avg`, `P50`, `P95`, `P99` in milliseconds), and process RSS delta / OS peak working set (`psutil`), followed by a separate 5,000-call `tracemalloc` pass so Python allocation hooks do not distort latency percentiles.
   - Inline runtime invariants (`assert_runtime_invariants`) execute on every single call.
2. **100,000-Call Multi-Threaded Benchmark**:
   - Partitions the 100,000 calls across 4 worker threads (`ThreadPoolExecutor`) to quantify CPython GIL behavior on CPU-bound regex/checksum evaluation.
3. **End-to-End SQLite WAL Batch, Concurrency & Audit Completeness Benchmark**:
   - Injects `200` malformed rows (`{"call_id": "", "transcript": None}`) into `10,000` valid synthetic calls (`10,200` total) and processes them through `process_json_records`.
   - Verifies `count(CallRecord) == count(AuditRecord) == 10,000`, `count(BatchFailure) == 200`, exact `AlertRecord` parity for `high`/`critical` confirmed calls, `0` new inserts on `100` duplicate replays, and `8`-thread concurrent race integrity (`8` threads racing on `BENCH-CONC-SHARED` + `80` distinct calls).
4. **Live Invariant Verification**:
   - Executes `run_all_invariant_verifications()` covering all 10 non-negotiable invariants on an isolated SQLite WAL database.

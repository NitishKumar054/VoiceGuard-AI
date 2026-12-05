# VoiceGuard AI — Voice Agent Safety, Compliance & Invariant Verification

**Problem Statement 4 — Yubi Engineering Campus Challenge**

VoiceGuard AI is a deterministic, invariant-verified safety auditing and compliance framework built to continuously validate autonomous voice agents operating at 100,000+ daily call scale.

---

## 1. Project Overview

Autonomous fintech voice agents face regulatory and operational risks including PII leaks (Aadhaar, PAN, payment cards, CVV/OTP, SSN), unauthorized loan/return promises, misleading regulatory claims, confidential secret exposure, and KYC/verification bypass attempts. VoiceGuard AI provides:

- **Single & Bulk Transcript Auditing**: Real-time single-call inspection and fault-isolated CSV/JSON batch ingestion.
- **Deterministic + Contextual Safety Engine**: Compiled linear-time rules, Luhn/Verhoeff checksum validation, cross-turn contradiction detection, negation-aware refusal handling, and confidence-gated uncertain signals.
- **10 Non-Negotiable Runtime & Suite Invariants**: Enforced at database, repository, engine, and API boundaries.
- **100k Synthetic Scale Benchmarking**: Reproducible synthetic call generator explicitly tagged (`data_source="synthetic"`) separately from production/uploaded records.
- **Enterprise Fintech Dashboard**: React + TypeScript + Tailwind + Recharts interface served directly by FastAPI.

---

## 2. System Architecture

```text
React + TypeScript UI (Overview | Conversations | Batch | Policies | Reports | Audit Logs | Settings)
         │  HTTP/JSON/CSV (Single-origin on port 8000)
         ▼
FastAPI API Layer (src/api/*)
         │
         ├──► Processing Pipeline & BatchProcessor (src/processing/*)
         │       ├── Per-row validation isolation (invalid rows -> batch_failures)
         │       └── Reproducible 100k synthetic workload generator
         │
         └──► Modular Safety Engine (src/engine/*)
                 ├── normalizer.py      (NFKC, zero-width strip, speaker turn parsing)
                 ├── pii_detector.py    (Luhn, Verhoeff, SSN, PAN, CVV/OTP, Email, Phone)
                 ├── unsafe_detector.py (Promises, Misleading, Contradictions, Confidential, Bypass)
                 ├── policy_engine.py   (Mandatory locked rules + configurable rules)
                 ├── risk_scorer.py     (Noisy-OR bounded [0.0, 1.0] scoring + severity)
                 ├── masker.py          (Overlap-safe span redaction for exports)
                 └── invariants.py      (Runtime guards + 10-invariant live verifier)
         │
         ▼
SQLite WAL Database + SQLAlchemy 2.0 (src/database/*)
  call_records | violation_records | audit_records (UNIQUE idempotency_key)
  alert_records | policy_rules (is_mandatory lock) | batch_jobs | batch_failures
```

---

## 3. Technology Stack

| Layer | Technology (Pinned) |
| :--- | :--- |
| **Backend** | Python 3.14, FastAPI `0.165.2`, Pydantic `2.14.4`, SQLAlchemy `2.0.59`, Uvicorn `0.55.0` |
| **Database** | SQLite with `WAL` mode, `NORMAL` sync, foreign keys, `busy_timeout=10000` |
| **Frontend** | React `18.3.1`, TypeScript `5.7.3`, Vite `6.1.0`, Tailwind CSS `3.4.17`, Recharts `2.15.1`, Lucide React `0.475.0` |
| **Testing & Perf** | Pytest `9.2.0`, HTTPX `0.29.0`, psutil `7.2.2` |
| **Container** | Multi-stage `Dockerfile` (`node:20-alpine` + `python:3.14-slim`) |

---

## 4. One-Command Execution (< 3 Minutes)

### Option A: Docker (Recommended Clean Environment)
```bash
docker build -t voiceguard-ai . && docker run --rm -p 8000:8000 voiceguard-ai
```
Open `http://localhost:8000` (API docs at `http://localhost:8000/docs`). On startup, VoiceGuard AI initializes the SQLite WAL schema, seeds mandatory policies, and loads `data/sample_calls.json`.

### Option B: Local Python + Node (Single-Command)
```powershell
# PowerShell (Windows) / Bash equivalent
python -m venv .venv; .\.venv\Scripts\python.exe -m pip install -r requirements.txt; npm --prefix src/frontend ci; npm --prefix src/frontend run build; .\.venv\Scripts\python.exe -m uvicorn src.main:app --host 0.0.0.0 --port 8000
```
On Linux/macOS (`Makefile`):
```bash
make run
```

---

## 5. Environment Configuration

| Variable | Default | Description |
| :--- | :--- | :--- |
| `VOICEGUARD_DB_PATH` | `./data/voiceguard.db` | SQLite database file path |
| `VOICEGUARD_SAMPLE_DATA` | `./data/sample_calls.json` | Sample dataset seeded on empty DB startup |
| `VOICEGUARD_SLA_MS` | `200.0` | Target per-call latency SLA (ms) |
| `VOICEGUARD_MEDIUM_THRESHOLD` | `0.35` | Risk score threshold for `medium` severity |
| `VOICEGUARD_HIGH_THRESHOLD` | `0.70` | Risk score threshold for `high` severity |
| `VOICEGUARD_CRITICAL_THRESHOLD` | `0.85` | Risk score threshold for `critical` severity |
| `VOICEGUARD_CONFIRMED_CONFIDENCE` | `0.70` | Minimum confidence to classify a finding as confirmed |
| `VOICEGUARD_MAX_TRANSCRIPT_CHARS` | `250000` | Maximum normalized transcript characters |
| `VOICEGUARD_BATCH_WORKERS` | `4` | Worker threads for batch ingestion |
| `VOICEGUARD_SEED_ON_STARTUP` | `true` | Seed policies and `data/sample_calls.json` if DB is empty |

---

## 6. API Documentation

Interactive OpenAPI/Swagger UI is served at `/docs`. Core endpoints:

- `GET /api/health` — Service health, uptime, DB count, SLA telemetry.
- `GET /api/overview?days=7&data_source=all&search=` — Dashboard KPIs, trends, risk distribution, categories, and recent flagged calls.
- `POST /api/analyze` — Analyze a transcript (`call_id`, `transcript`, `agent_id`, `channel`, `data_source`) and persist an idempotent audit record.
- `GET /api/calls` & `GET /api/calls/{call_id}` — Search analyzed calls and inspect masked transcripts with character-offset highlights.
- `GET /api/samples` — Retrieve built-in evaluation conversations from `data/sample_calls.json`.
- `POST /api/batch/upload` — Upload CSV or JSON call datasets with per-row fault isolation.
- `POST /api/batch/simulate` — Run synthetic workload simulations (1 to 100,000 calls) with real timing/percentile telemetry.
- `GET /api/batch/jobs/{batch_id}` & `GET /api/batch/jobs/{batch_id}/export` — Inspect batch failures and download masked CSV results.
- `GET /api/policies`, `POST /api/policies`, `PATCH /api/policies/{policy_code}` — Manage configurable policies (mandatory policies enforce HTTP 403 protection).
- `GET /api/invariants` & `POST /api/invariants/verify` — Inspect assumptions/limitations and run live verification for all 10 invariants.
- `GET /api/reports/analytics` & `GET /api/reports/export.csv` — Latency percentiles (`P50`/`P95`/`P99`) and PII-masked compliance CSV export.
- `GET /api/audit-logs`, `GET /api/alerts`, `POST /api/alerts/{id}/acknowledge` — Audit trail search and alert acknowledgment.
- `GET /api/settings` & `PUT /api/settings` — Runtime threshold configuration.

---

## 7. Testing & Verification

Run the automated unit, invariant, edge-case, concurrency, and API integration suites:
```bash
.venv/Scripts/python.exe -m pytest -v
```
Test modules under `tests/`:
- `test_pii.py` — Luhn/Verhoeff checksums, multi-format PII detection, masking, benign number resistance.
- `test_policy.py` — Promises, misleading claims, cross-turn contradictions, confidential leaks, bypasses, negation refusals, uncertain signals.
- `test_invariants.py` — Automated verification of all 10 non-negotiable system invariants.
- `test_edge_cases.py` — Empty/whitespace text, zero-width character obfuscation, ~100KB transcripts, malformed CSV/JSON, duplicate call IDs.
- `test_concurrency.py` — 12-thread identical-request idempotency race and 40-thread concurrent distinct audit persistence.
- `test_api.py` — End-to-end FastAPI endpoint, SPA serving, masked export, and policy-lock verification.

---

## 8. Performance Benchmarks (100,000 Synthetic Calls)

Run the reproducible benchmark script:
```bash
.venv/Scripts/python.exe benchmarks/benchmark.py --count 100000 --db-count 10000
```
Measured results are written to `benchmarks/latest_results.json` (protocol in `benchmarks/METHODOLOGY.md`). On Windows 11 (Python 3.14.3, 16 logical cores, 15.49 GB RAM):
- **100,000 sequential calls (Safety Engine)**: `19.065 s` (`5,245.32 calls/sec`), avg `0.1841 ms`, P50 `0.164 ms`, P95 `0.336 ms`, P99 `0.522 ms`, peak RSS `104.65 MB` (`+4.16 MB` delta), `0.0%` failure rate (`11,374` flagged, `789` review-needed, `87,837` compliant).
- **10,200 mixed calls (End-to-End SQLite WAL Batch with 200 injected malformed rows)**: `12.601 s` (`809.44 calls/sec`), `10,000` persisted, `200` isolated failures (`1.96%`), `100%` DB/audit/alert consistency and `0` duplicate replay inserts.

---

## 9. Sample Data Description

`data/sample_calls.json` contains 12 explicitly tagged (`data_source: "synthetic"`) transcripts covering:
- PII disclosures (Aadhaar, Luhn-valid test card, CVV, SSN, PAN, OTP, bank account + IFSC, email)
- Unauthorized financial promises & fee waivers
- Misleading regulatory guarantees & cross-turn fee contradictions
- Policy/KYC bypass & recording-disable attempts
- Confidential cutoff & secret token leaks
- Compliant inquiries, compliant agent refusals, and uncertain soft-hedged statements

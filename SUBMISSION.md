**Submission Header:** Problem 4 – AI Voice Agent Safety & Invariant Verification
**Candidate Name:** [Nitish Kumar — Verify Full Name]
**Institution & Roll Identifier:** [College Name | Roll Number]
**GitHub Repository Link:** [Public GitHub Repository URL]
**Target Commit Hash:** [Exact 7-to-40 character Git Commit SHA]

---

### 1. Problem Definition
Autonomous voice agents executing financial workflows at 100,000 daily calls (~1.16 calls/sec average, 10–20× burst peaks) create severe compliance risks: PII leakage, unauthorized loan/return guarantees, misleading claims, confidential internal disclosures, and KYC bypasses. Manual sampling audits <1% of calls post-hoc. We require a deterministic, continuously verifiable auditing framework enforcing strict invariants, fault-isolated batch ingestion, idempotent audit trails, and explicit separation between synthetic and production traffic.

### 2. Solution Approach with Use Case
VoiceGuard AI operates as a centralized compliance sidecar and audit console:
1. **Ingest:** Transcripts arrive via `POST /api/analyze` (real-time call close) or CSV/JSON upload (`POST /api/batch/upload`).
2. **Normalize & Detect:** Transcripts undergo Unicode NFKC and zero-width stripping, speaker-turn parsing, checksum-validated PII detection, and negation-aware policy scanning.
3. **Score & Gate:** Confirmed findings feed a bounded `[0, 1]` risk score; uncertain hedges below `0.70` confidence route to `review_needed` without falsely flagging compliant calls.
4. **Enforce & Alert:** High/critical confirmed breaches trigger deduplicated alerts, masked evidence persists idempotently, and compliance teams export masked CSVs.

*Trade-Off:* Deterministic compiled rules and checksums were chosen over runtime LLM-as-a-judge scoring for mandatory checks to guarantee sub-millisecond latency, zero external API failure modes, and reproducible invariant proofs.

### 3. User Interface Design
Built with React, TypeScript, Tailwind CSS, and Recharts in an enterprise fintech layout (dark navy `#0E172A` sidebar, crisp white cards on `#F4F6FA` workspace, muted blue `#1D4ED8` accents, subtle semantic badges). Seven functional views—Overview, Conversations, Batch Analysis, Policies & Invariants, Reports, Audit Logs, and Settings—display live backend data, highlight exact character spans, separate `Synthetic` vs `Production/Uploaded` records, and execute the 10-invariant suite on demand.

### 4. System Architecture & Technical Approach
- **PII & Masking (`pii_detector.py`, `masker.py`):** Linear-time regexes paired with Luhn mod-10 (cards), Verhoeff checksum + context scoring (Aadhaar), SSN area/group exclusion, PAN, IFSC, CVV/OTP, email, and phone patterns. Overlapping spans merge before `[REDACTED:<TYPE>]` substitution.
- **Policy & Risk Engine (`unsafe_detector.py`, `policy_engine.py`, `risk_scorer.py`):** Turn-aware scanner detects unauthorized promises, regulatory misstatements, cross-turn fee/interest contradictions, credential leaks, and bypasses. Confirmed risks aggregate via noisy-OR: $R = \text{clip}(1 - \prod_i (1 - w_i c_i) + b, 0, 1)$.
- **Persistence (`database/`):** SQLite in `WAL` mode (`synchronous=NORMAL`, `busy_timeout=10000`) with `AuditRecord.idempotency_key` (`SHA-256(call_id|transcript_hash|policy_version)`) `UNIQUE` constraint and savepoint conflict recovery.

### 5. Invariants, Concurrency & Edge Conditions
All 10 invariants are verified in `tests/test_invariants.py` and `src/engine/invariants.py`: (1) risk in `[0,1]`, (2) PII masked in exports, (3) every analysis audited, (4) high-severity alerts created, (5) invalid rows isolated in batches, (6) idempotent reprocessing, (7) explicit `BatchFailure` accounting, (8) mandatory rules immutable (`403` + engine lock), (9) 12-thread race-free SQLite WAL writes, (10) compliant refusals/uncertain hedges never falsely flagged. Edge tests (`test_edge_cases.py`) cover empty text, zero-width obfuscation, ~100KB transcripts (<1s), malformed CSV/JSON, and duplicate batch IDs.

### 6. Empirical Benchmarks & Performance Metrics
Measured via `benchmarks/benchmark.py` on Windows 11 (Python `3.14.3`, 16 logical cores, 15.49 GB RAM; synthetic mix: 86% compliant, 14% mixed violations):
- **100,000 Sequential Calls (Engine):** `19.065 s`, **`5,245.32 calls/sec`**, avg `0.1841 ms`, P50 `0.164 ms`, P95 `0.336 ms`, P99 `0.522 ms`, peak RSS `104.65 MB` (`+4.16 MB` delta), `0.0%` failed (`11,374` flagged).
- **100,000 Threaded Calls (4 Workers):** `19.536 s` (`5,118.76 calls/sec`), reflecting CPython GIL limits on pure-Python CPU regex loops.
- **10,200 Mixed Calls (SQLite WAL Batch, 200 malformed rows):** `12.601 s` (`809.44 calls/sec`), `10,000` persisted/audited, `200` isolated failures (`1.96%`), `0` duplicate inserts.

All 25 Pytest cases pass (`1.31 s` local, `1.08 s` in Docker).

### 7. Trade-Off Analysis & Scalability Limits
- **GIL vs Multiprocessing:** CPU-bound regex scanning favors single-process loops or `ProcessPoolExecutor` over `ThreadPoolExecutor` (`5,245` vs `5,119` calls/sec).
- **10× Scale Bottleneck (1M daily calls):** SQLite's single-writer lock caps end-to-end throughput around `~809 rows/sec`. Remediation: migrate audit/call tables to partitioned PostgreSQL, decouple ingestion via Kafka/Redis Streams, and scale stateless FastAPI workers horizontally.

### 8. AI Assistance Audit Log
- **Tools Used:** Google Antigravity coding assistant (Gemini model) for architecture scaffolding, module implementation, React UI, and test authoring.
- **Genuine Flaw Diagnosed & Corrected:** Initial AI-generated `UnsafeDetector` scanned transcripts as a flat string with a 65-character negation window. Automated `INV-10` testing failed (`status=flagged`, `risk=0.9024`) when a *Customer* asked *"Can we skip KYC and guarantee my loan?"* and the *Agent* refused (*"No, I cannot skip KYC or guarantee loan approval"*). Diagnosis revealed missing speaker-turn attribution and an insufficient negation boundary across `"or"` clauses. Fixed by adding speaker-turn attribution, interrogative customer-question filtering, and a 110-char sentence-bounded negation window (`INV-10` and `test_negation_and_compliant_refusal_not_flagged` passed). Additionally, `max_transcript_chars=100000` silently truncated the tail of a 100.8KB adversarial transcript in `test_extremely_long_transcript_linear_latency`, diagnosed and raised to `250000`.

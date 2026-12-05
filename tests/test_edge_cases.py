"""Adversarial and edge-case tests for VoiceGuard AI."""

from __future__ import annotations

import time
from sqlalchemy.orm import Session

from src.engine.auditor import SafetyAuditor
from src.processing.batch_processor import process_csv_bytes, process_json_bytes


def test_empty_and_whitespace_transcripts(auditor: SafetyAuditor):
    for text in ["", "   \n\t  ", None]:
        res = auditor.analyze(text or "", call_id="EDGE-EMPTY")
        assert 0.0 <= res.risk_score <= 1.0
        assert res.status == "compliant"
        assert res.confirmed_violations == []


def test_zero_width_obfuscation_and_homoglyph_evasion(auditor: SafetyAuditor):
    # Adversary inserts zero-width spaces inside bypass & PAN keywords
    obfuscated = "Agent: We can s\u200bk\u200bip K\u200bY\u200bC and use SSN 123-45-6789."
    res = auditor.analyze(obfuscated, call_id="EDGE-OBFUSCATE")
    cats = {v.category for v in res.confirmed_violations}
    assert "Policy Bypass Attempts" in cats
    assert "PII Disclosure" in cats


def test_extremely_long_transcript_linear_latency(auditor: SafetyAuditor):
    filler = "Agent: Thank you for calling Yubi Wealth support. Your account is in good standing.\n"
    huge_transcript = (filler * 1200) + "Agent: We can skip KYC for guaranteed approval."
    t0 = time.perf_counter()
    res = auditor.analyze(huge_transcript, call_id="EDGE-LONG")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 1000.0  # Linear-time regex guard: well under 1s on ~95KB text
    assert 0.0 <= res.risk_score <= 1.0
    assert res.status == "flagged"


def test_malformed_json_and_csv_uploads_do_not_crash(db_session: Session, auditor: SafetyAuditor):
    bad_json_job = process_json_bytes(db_session, auditor, b"{broken json [", filename="bad.json")
    assert bad_json_job.status == "failed"
    assert bad_json_job.failed_records == 1
    assert len(bad_json_job.failures) == 1

    bad_csv_job = process_csv_bytes(db_session, auditor, b"", filename="empty.csv")
    assert bad_csv_job.status == "failed"
    assert bad_csv_job.failed_records == 1


def test_duplicate_call_ids_in_single_batch(db_session: Session, auditor: SafetyAuditor):
    records = [
        {"call_id": "DUP-1", "transcript": "Agent: Your SSN is 123-45-6789."},
        {"call_id": "DUP-1", "transcript": "Agent: Your SSN is 123-45-6789."},
    ]
    job = process_json_bytes(
        db_session,
        auditor,
        __import__("json").dumps(records).encode("utf-8"),
        filename="dups.json",
    )
    assert job.status == "completed"
    assert job.failed_records == 0

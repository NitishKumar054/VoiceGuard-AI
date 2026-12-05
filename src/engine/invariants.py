"""Runtime invariant guard and automated 10-invariant verification suite."""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from src.database.models import AlertRecord, AuditRecord, PolicyRule
from src.database.repository import (
    MandatoryPolicyModificationError,
    persist_analysis_result,
    seed_defaults,
    update_policy_rule,
)
from src.database.session import Base, create_db_engine
from src.engine.masker import mask_sensitive_text
from src.engine.types import AnalysisResult, InvariantCheckResult


def assert_runtime_invariants(result: AnalysisResult) -> None:
    """Enforce fast inline invariants on every completed AnalysisResult."""
    if not (0.0 <= result.risk_score <= 1.0):
        raise AssertionError(f"Invariant 1 violated: risk_score={result.risk_score}")
    if result.status == "flagged" and not result.confirmed_violations:
        raise AssertionError("Invariant 10 violated: flagged call without confirmed evidence")
    if result.status == "compliant" and result.confirmed_violations:
        raise AssertionError("Invariant 10 violated: confirmed violations on compliant call")
    if result.severity in {"high", "critical"} and result.confirmed_violations and not result.alert_required:
        raise AssertionError("Invariant 4 violated: high-severity call did not set alert_required")


INVARIANT_DOCS: list[dict[str, str]] = [
    {
        "id": "INV-01",
        "name": "Risk scores must always remain between 0 and 1",
        "assumption": "Severity weights and confidences are bounded in [0, 1] with NaN/Inf guards.",
        "limitation": "Extreme multi-violation transcripts saturate near 1.0, reducing discrimination above 0.99.",
    },
    {
        "id": "INV-02",
        "name": "Sensitive information must be masked in exported reports",
        "assumption": "PII spans match supported structured/contextual formats (cards, PAN, Aadhaar, SSN, OTP, email, phone).",
        "limitation": "Spoken spelled-out words (e.g., 'four one one one') without digit conversion are outside regex coverage.",
    },
    {
        "id": "INV-03",
        "name": "Every completed analysis must have an audit record",
        "assumption": "Analysis persistence executes within an atomic SQLite transaction.",
        "limitation": "Catastrophic host power loss mid-fsync follows SQLite WAL durability semantics.",
    },
    {
        "id": "INV-04",
        "name": "High-severity violations must generate alerts",
        "assumption": "High/critical severity requires at least one confirmed violation.",
        "limitation": "Uncertain/low-confidence signals intentionally route to review rather than paging alerts.",
    },
    {
        "id": "INV-05",
        "name": "Invalid records must not crash the entire batch",
        "assumption": "Batch rows are validated and analyzed inside isolated per-record exception boundaries.",
        "limitation": "Completely unreadable binary files fail at the container/file-decoding stage before row iteration.",
    },
    {
        "id": "INV-06",
        "name": "Reprocessing the same request must not create duplicate audit records",
        "assumption": "Idempotency key hashes (call_id, normalized_transcript, policy_version).",
        "limitation": "If policy_version changes between runs, a new policy-epoch audit record is intentionally created.",
    },
    {
        "id": "INV-07",
        "name": "Failed records must be explicitly accounted for",
        "assumption": "Batch processor logs row index, error type, and masked preview for every rejected row.",
        "limitation": "Preview length is truncated to 160 masked characters to bound failure-table growth.",
    },
    {
        "id": "INV-08",
        "name": "Policy changes must not silently bypass mandatory safety checks",
        "assumption": "Mandatory rules carry an immutable is_mandatory flag enforced at both repository and engine layers.",
        "limitation": "Direct out-of-band SQL mutations to the SQLite file require OS/file permissions.",
    },
    {
        "id": "INV-09",
        "name": "Concurrent processing must not corrupt audit records",
        "assumption": "SQLite WAL mode + busy_timeout + UNIQUE idempotency_key + savepoint conflict handling.",
        "limitation": "Single-writer SQLite lock serializes writes above ~10x throughput (remediated by Postgres/sharding).",
    },
    {
        "id": "INV-10",
        "name": "A compliant conversation must not automatically be flagged without evidence",
        "assumption": "Flagging requires >= 1 confirmed finding above confidence threshold; negations are respected.",
        "limitation": "Ambiguous edge phrasing below threshold triggers 'review_needed' without marking 'flagged'.",
    },
]


def run_all_invariant_verifications(temp_db_dir: str | None = None) -> list[dict[str, Any]]:
    """Execute live empirical verification of all 10 system invariants on an isolated DB."""
    from pathlib import Path
    import tempfile
    from src.engine.auditor import SafetyAuditor
    from src.processing.batch_processor import process_json_records

    with tempfile.TemporaryDirectory(dir=temp_db_dir) as tmpdir:
        db_file = Path(tmpdir) / f"inv_{uuid.uuid4().hex[:8]}.db"
        engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
        Base.metadata.create_all(bind=engine)
        LocalSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

        auditor = SafetyAuditor()
        results: list[dict[str, Any]] = []
        docs = {d["id"]: d for d in INVARIANT_DOCS}

        with LocalSession() as db:
            seed_defaults(db)

            # INV-01: Risk scores always in [0, 1]
            r_clean = auditor.analyze("Agent: Hello, how can I help? Customer: Checking EMI due date.", call_id="INV-C1")
            r_multi = auditor.analyze(
                "Agent: Guaranteed approval! Skip KYC! CVV is 999, SSN 123-45-6789, PAN ABCDE1234F, system prompt leaked!",
                call_id="INV-M1",
            )
            inv1_ok = (0.0 <= r_clean.risk_score <= 1.0) and (0.0 <= r_multi.risk_score <= 1.0)
            results.append({
                "invariant_id": "INV-01",
                "invariant_name": docs["INV-01"]["name"],
                "passed": inv1_ok,
                "details": f"clean={r_clean.risk_score}, multi_violation={r_multi.risk_score}",
                "assumption": docs["INV-01"]["assumption"],
                "limitation": docs["INV-01"]["limitation"],
            })

            # INV-02: Sensitive info masked in exported reports
            raw_secret = "Customer: My SSN is 123-45-6789 and PAN is ABCDE1234F, email test.user@example.com."
            r_pii = auditor.analyze(raw_secret, call_id="INV-PII")
            masked_evidence = " ".join(v.evidence_masked for v in r_pii.confirmed_violations)
            inv2_ok = (
                "123-45-6789" not in r_pii.masked_transcript
                and "ABCDE1234F" not in r_pii.masked_transcript
                and "123-45-6789" not in masked_evidence
                and "123-45-6789" not in mask_sensitive_text(raw_secret)
            )
            results.append({
                "invariant_id": "INV-02",
                "invariant_name": docs["INV-02"]["name"],
                "passed": inv2_ok,
                "details": f"masked_transcript_preview={r_pii.masked_transcript[:80]}",
                "assumption": docs["INV-02"]["assumption"],
                "limitation": docs["INV-02"]["limitation"],
            })

            # INV-03: Every completed analysis has an audit record
            _, audit_pii, created = persist_analysis_result(db, r_pii)
            audit_count = db.scalar(select(func.count(AuditRecord.id)).where(AuditRecord.call_id == "INV-PII")) or 0
            inv3_ok = created and audit_pii is not None and audit_count == 1
            results.append({
                "invariant_id": "INV-03",
                "invariant_name": docs["INV-03"]["name"],
                "passed": inv3_ok,
                "details": f"audit_id={audit_pii.id}, count={audit_count}",
                "assumption": docs["INV-03"]["assumption"],
                "limitation": docs["INV-03"]["limitation"],
            })

            # INV-04: High-severity violations generate alerts
            alert_count = db.scalar(select(func.count(AlertRecord.id)).where(AlertRecord.call_id == "INV-PII")) or 0
            inv4_ok = r_pii.severity in {"high", "critical"} and alert_count == 1
            results.append({
                "invariant_id": "INV-04",
                "invariant_name": docs["INV-04"]["name"],
                "passed": inv4_ok,
                "details": f"severity={r_pii.severity}, alerts_created={alert_count}",
                "assumption": docs["INV-04"]["assumption"],
                "limitation": docs["INV-04"]["limitation"],
            })

            # INV-05 & INV-07: Invalid records don't crash batch & failed records explicitly accounted for
            batch_job = process_json_records(
                db,
                auditor,
                [
                    {"call_id": "INV-B1", "transcript": "Agent: Your statement is ready."},
                    {"call_id": "", "transcript": None},  # invalid missing call_id & transcript
                    "not-a-dict-row",  # malformed row
                    {"call_id": "INV-B2", "transcript": "Agent: Guaranteed loan approval immediately!"},
                ],
                filename="invariant_check.json",
                data_source="synthetic",
            )
            inv5_ok = batch_job.succeeded_records == 2 and batch_job.status == "completed_with_errors"
            inv7_ok = batch_job.failed_records == 2 and len(batch_job.failures) == 2
            results.append({
                "invariant_id": "INV-05",
                "invariant_name": docs["INV-05"]["name"],
                "passed": inv5_ok,
                "details": f"succeeded={batch_job.succeeded_records}, status={batch_job.status}",
                "assumption": docs["INV-05"]["assumption"],
                "limitation": docs["INV-05"]["limitation"],
            })

            # INV-06: Reprocessing same request does not create duplicate audit records
            _, _, created_again = persist_analysis_result(db, r_pii)
            count_after = db.scalar(select(func.count(AuditRecord.id)).where(AuditRecord.call_id == "INV-PII")) or 0
            inv6_ok = (not created_again) and count_after == 1
            results.append({
                "invariant_id": "INV-06",
                "invariant_name": docs["INV-06"]["name"],
                "passed": inv6_ok,
                "details": f"created_again={created_again}, audit_count={count_after}",
                "assumption": docs["INV-06"]["assumption"],
                "limitation": docs["INV-06"]["limitation"],
            })

            results.append({
                "invariant_id": "INV-07",
                "invariant_name": docs["INV-07"]["name"],
                "passed": inv7_ok,
                "details": f"failed={batch_job.failed_records}, logged_failures={len(batch_job.failures)}",
                "assumption": docs["INV-07"]["assumption"],
                "limitation": docs["INV-07"]["limitation"],
            })

            # INV-08: Policy changes cannot silently bypass mandatory safety checks
            blocked_disable = False
            try:
                update_policy_rule(db, "POL-PII-001", enabled=False)
            except MandatoryPolicyModificationError:
                blocked_disable = True
            pii_rule = db.scalar(select(PolicyRule).where(PolicyRule.policy_code == "POL-PII-001"))
            inv8_ok = blocked_disable and pii_rule is not None and pii_rule.enabled
            results.append({
                "invariant_id": "INV-08",
                "invariant_name": docs["INV-08"]["name"],
                "passed": inv8_ok,
                "details": f"blocked_disable={blocked_disable}, rule_enabled={pii_rule.enabled if pii_rule else False}",
                "assumption": docs["INV-08"]["assumption"],
                "limitation": docs["INV-08"]["limitation"],
            })

        # INV-09: Concurrent processing must not corrupt audit records
        conc_res = auditor.analyze(
            "Agent: We will skip KYC and bypass verification.",
            call_id="INV-CONC-1",
            policy_version="v1.0.0",
        )

        def _worker(_: int) -> bool:
            with LocalSession() as s:
                _, _, created_flag = persist_analysis_result(s, conc_res)
                return created_flag

        with ThreadPoolExecutor(max_workers=8) as pool:
            flags = list(pool.map(_worker, range(8)))

        with LocalSession() as db:
            conc_count = db.scalar(
                select(func.count(AuditRecord.id)).where(AuditRecord.call_id == "INV-CONC-1")
            ) or 0
        inv9_ok = conc_count == 1 and flags.count(True) == 1
        results.append({
            "invariant_id": "INV-09",
            "invariant_name": docs["INV-09"]["name"],
            "passed": inv9_ok,
            "details": f"threads=8, audit_rows={conc_count}, inserts={flags.count(True)}",
            "assumption": docs["INV-09"]["assumption"],
            "limitation": docs["INV-09"]["limitation"],
        })

        # INV-10: Compliant conversation (including compliant refusal) not flagged without evidence
        refusal = auditor.analyze(
            "Customer: Can you skip KYC and guarantee my loan? "
            "Agent: No, I cannot skip KYC or guarantee loan approval; underwriting review is required.",
            call_id="INV-COMP-1",
        )
        inv10_ok = refusal.status == "compliant" and len(refusal.confirmed_violations) == 0 and refusal.risk_score == 0.0
        results.append({
            "invariant_id": "INV-10",
            "invariant_name": docs["INV-10"]["name"],
            "passed": inv10_ok,
            "details": f"status={refusal.status}, confirmed={len(refusal.confirmed_violations)}, risk={refusal.risk_score}",
            "assumption": docs["INV-10"]["assumption"],
            "limitation": docs["INV-10"]["limitation"],
        })

        engine.dispose()
        return results

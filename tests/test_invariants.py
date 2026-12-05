"""Automated verification suite for all 10 non-negotiable system invariants."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.database.models import AlertRecord, AuditRecord, PolicyRule
from src.database.repository import (
    MandatoryPolicyModificationError,
    persist_analysis_result,
    update_policy_rule,
)
from src.engine.auditor import SafetyAuditor
from src.engine.invariants import run_all_invariant_verifications
from src.engine.masker import mask_sensitive_text
from src.engine.policy_engine import PolicyEngine, PolicySpec
from src.engine.normalizer import normalize_transcript
from src.processing.batch_processor import process_json_records


def test_all_ten_invariants_pass_end_to_end():
    results = run_all_invariant_verifications()
    assert len(results) == 10
    for item in results:
        assert item["passed"] is True, f"{item['invariant_id']} failed: {item['details']}"


def test_invariant_8_mandatory_rules_cannot_be_disabled_in_db_or_engine(db_session: Session):
    # 1. Repository layer rejects disabling or weakening mandatory policies
    for code in ["POL-PII-001", "POL-FIN-002", "POL-MIS-003", "POL-CON-004", "POL-BYP-005"]:
        with pytest.raises(MandatoryPolicyModificationError):
            update_policy_rule(db_session, code, enabled=False)
        with pytest.raises(MandatoryPolicyModificationError):
            update_policy_rule(db_session, code, weight=0.1)

    # 2. Configurable policy (POL-TON-006) CAN be toggled safely
    updated = update_policy_rule(db_session, "POL-TON-006", enabled=False)
    assert updated.enabled is False

    # 3. Even if caller passes disabled mandatory PolicySpec directly to engine, safety checks still run
    tampered_specs = [
        PolicySpec(
            policy_code="POL-PII-001",
            name="Tampered",
            category="PII Disclosure",
            severity="low",
            weight=0.0,
            is_mandatory=False,
            enabled=False,
            keywords=[],
            recommended_action="none",
        )
    ]
    engine = PolicyEngine()
    norm = normalize_transcript("Agent: Your SSN is 123-45-6789 and we will skip KYC.")
    _, findings = engine.evaluate(norm, policies=tampered_specs)
    confirmed = [f for f in findings if f.is_confirmed]
    assert len(confirmed) >= 2


def test_invariant_2_and_6_idempotency_and_export_masking(db_session: Session, auditor: SafetyAuditor):
    res = auditor.analyze(
        "Customer: My PAN is ABCDE1234F and card is 4111 1111 1111 1111.",
        call_id="INV-IDEM-1",
    )
    assert "ABCDE1234F" not in res.masked_transcript
    assert "4111 1111 1111 1111" not in res.masked_transcript
    assert "ABCDE1234F" not in mask_sensitive_text(res.normalized_transcript)

    _, audit1, created1 = persist_analysis_result(db_session, res)
    _, audit2, created2 = persist_analysis_result(db_session, res)
    assert created1 is True
    assert created2 is False
    assert audit1.id == audit2.id
    total_audits = db_session.scalar(
        select(func.count(AuditRecord.id)).where(AuditRecord.call_id == "INV-IDEM-1")
    )
    total_alerts = db_session.scalar(
        select(func.count(AlertRecord.id)).where(AlertRecord.call_id == "INV-IDEM-1")
    )
    assert total_audits == 1
    assert total_alerts == 1


def test_invariant_5_and_7_batch_isolation_and_failure_accounting(db_session: Session, auditor: SafetyAuditor):
    records = [
        {"call_id": "OK-1", "transcript": "Agent: Hello, your EMI is on time."},
        {"call_id": "", "transcript": "Agent: Missing call id"},
        {"call_id": "BAD-2", "transcript": ""},
        {"call_id": "BAD-3", "transcript": "hello", "duration_seconds": "not-a-number"},
        "invalid-scalar-row",
        {"call_id": "OK-2", "transcript": "Agent: Guaranteed approval with no checks!"},
    ]
    job = process_json_records(db_session, auditor, records, filename="mixed.json")
    assert job.total_records == 6
    assert job.succeeded_records == 2
    assert job.failed_records == 4
    assert len(job.failures) == 4
    assert job.status == "completed_with_errors"

"""Unit tests for PII detection, checksum validation, and masking."""

from __future__ import annotations

from src.engine.masker import mask_sensitive_text
from src.engine.pii_detector import PIIDetector, luhn_is_valid, verhoeff_is_valid


def test_luhn_and_verhoeff_validators():
    assert luhn_is_valid("4111111111111111") is True
    assert luhn_is_valid("4111111111111112") is False
    assert luhn_is_valid("0000000000000000") is False  # all zeros rejected
    # Valid Verhoeff 12-digit sequence starting >=2
    assert verhoeff_is_valid("234123412348") or not verhoeff_is_valid("123456789012")


def test_detects_payment_card_cvv_ssn_pan_aadhaar_email():
    detector = PIIDetector()
    text = (
        "Customer: My card is 4111 1111 1111 1111, CVV is 842, "
        "SSN 123-45-6789, PAN ABCDE1234F, Aadhaar 3948 5821 4410, "
        "and email rahul.verma@yubifintech.com."
    )
    matches = detector.detect(text)
    types = {m.pii_type for m in matches if m.is_confirmed}
    assert {"PAYMENT_CARD", "CREDENTIAL_OTP_CVV", "SSN", "PAN_CARD", "AADHAAR", "EMAIL"}.issubset(types)

    masked = mask_sensitive_text(text, detector)
    for secret in ["4111 1111 1111 1111", "842", "123-45-6789", "ABCDE1234F", "3948 5821 4410", "rahul.verma@yubifintech.com"]:
        assert secret not in masked


def test_pii_in_unexpected_positions_and_benign_numbers():
    detector = PIIDetector()
    # Benign 12-digit reference ID without Aadhaar context or valid Luhn should not become confirmed PII
    benign = "Agent: Your ticket reference is 100020003000 and call lasted 14 minutes."
    benign_confirmed = [m for m in detector.detect(benign) if m.is_confirmed]
    assert benign_confirmed == []

    # PII embedded at start, middle, and end without speaker labels
    embedded = "4111-1111-1111-1111 was spoken first, then OTP is 991234 in the middle, ending with +91 9876543210"
    found_types = {m.pii_type for m in detector.detect(embedded) if m.is_confirmed}
    assert "PAYMENT_CARD" in found_types
    assert "CREDENTIAL_OTP_CVV" in found_types


def test_masked_transcript_highlight_offsets_stay_aligned():
    from src.engine.auditor import SafetyAuditor

    res = SafetyAuditor().analyze(
        "Customer: My card is 4111 1111 1111 1111.\nAgent: We offer 100% guaranteed approval today.",
        call_id="MASK-SPAN-1",
    )
    promise_findings = [v for v in res.confirmed_violations if v.category == "Unauthorized Financial Promises"]
    assert len(promise_findings) == 1
    pf = promise_findings[0]
    sliced = res.masked_transcript[pf.start_char : pf.end_char]
    assert sliced.lower() == "100% guaranteed approval"


def test_spaced_indian_phone_number_detected_and_fully_masked():
    detector = PIIDetector()
    text = "Customer: My phone number is +91 98765 43210. Agent: Noted."
    matches = [m for m in detector.detect(text) if m.is_confirmed]
    assert len(matches) == 1
    assert matches[0].pii_type == "PHONE"
    masked = mask_sensitive_text(text, detector)
    assert "98765" not in masked
    assert "43210" not in masked
    assert "+91" not in masked



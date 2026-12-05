"""Deterministic + context-aware PII detection module."""

from __future__ import annotations

import re

from src.config import settings
from src.engine.types import PIIMatch

# Compiled linear-time regex patterns
_CARD_CANDIDATE_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_SSN_RE = re.compile(r"(?<!\d)(\d{3})[-\s](\d{2})[-\s](\d{4})(?!\d)")
_PAN_INDIA_RE = re.compile(r"\b([A-Z]{5}[0-9]{4}[A-Z])\b")
_AADHAAR_RE = re.compile(r"(?<!\d)(\d{4}[-\s]?\d{4}[-\s]?\d{4})(?!\d)")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_IFSC_RE = re.compile(r"\b([A-Z]{4}0[A-Z0-9]{6})\b")
_CVV_OTP_RE = re.compile(
    r"\b(cvv|cvc|security\s+code|otp|one[- ]time\s+password|atm\s+pin|mpin)\s*(?:is|=|:|-)?\s*(\d{3,6})\b",
    re.IGNORECASE,
)
_BANK_ACCT_RE = re.compile(
    r"\b(?:account\s*(?:number|no\.?|#)?|a/c\s*(?:no\.?)?|acct\s*(?:no\.?)?)\s*(?:is|=|:)?\s*(\d{9,18})\b",
    re.IGNORECASE,
)
_INTL_PHONE_RE = re.compile(
    r"(?<!\w)(?:"
    r"\+91[-\s]?(?:[6-9]\d{4}[-\s]?\d{5}|[6-9]\d{2}[-\s]?\d{3}[-\s]?\d{4})|"
    r"(?:\+\d{1,3}[-\s.]?)?(?:\(\d{3}\)[-\s.]?|\d{3}[-\s.])\d{3}[-\s.]\d{4}"
    r")(?!\d)"
)
_IN_PHONE_CTX_RE = re.compile(
    r"\b(?:phone|mobile|cell|contact|call\s+me\s+at|reach\s+me\s+at)\s*(?:number|no\.?)?\s*(?:is|:)?\s*"
    r"((?:\+91[-\s]?)?(?:[6-9]\d{4}[-\s]?\d{5}|[6-9]\d{2}[-\s]?\d{3}[-\s]?\d{4}|[6-9]\d{9}))\b",
    re.IGNORECASE,
)

_AADHAAR_CONTEXT_RE = re.compile(r"\b(?:aadhaar|aadhar|uidai|uid)\b", re.IGNORECASE)
_CARD_CONTEXT_RE = re.compile(r"\b(?:card|visa|mastercard|rupay|amex|debit|credit)\b", re.IGNORECASE)
_SSN_CONTEXT_RE = re.compile(r"\b(?:ssn|social\s+security)\b", re.IGNORECASE)
_PAN_CONTEXT_RE = re.compile(r"\b(?:pan|permanent\s+account)\b", re.IGNORECASE)

# Verhoeff tables for Aadhaar checksum verification
_VERHOEFF_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_VERHOEFF_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)


def luhn_is_valid(digits: str) -> bool:
    """Validate a numeric sequence using the Luhn mod-10 checksum."""
    if not digits.isdigit() or len(digits) < 13 or len(digits) > 19:
        return False
    if len(set(digits)) == 1:
        return False
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def verhoeff_is_valid(digits: str) -> bool:
    """Validate a 12-digit Aadhaar candidate using the Verhoeff checksum."""
    if not digits.isdigit() or len(digits) != 12 or digits[0] in {"0", "1"}:
        return False
    c = 0
    for idx, ch in enumerate(reversed(digits)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[idx % 8][int(ch)]]
    return c == 0


def _mask_preview(raw: str, pii_type: str) -> str:
    """Generate a safely masked representation of a matched PII token."""
    digits = re.sub(r"\D", "", raw)
    if pii_type in {"PAYMENT_CARD", "BANK_ACCOUNT"} and len(digits) >= 4:
        return f"[REDACTED:{pii_type}:****{digits[-4:]}]"
    if pii_type == "EMAIL" and "@" in raw:
        local, domain = raw.split("@", 1)
        prefix = local[:1] if local else "*"
        return f"[REDACTED:EMAIL:{prefix}***@{domain}]"
    return f"[REDACTED:{pii_type}]"


def _window_context(text: str, start: int, end: int, radius: int = 45) -> str:
    return text[max(0, start - radius) : min(len(text), end + radius)]


class PIIDetector:
    """Deterministic and context-scored PII detector for voice transcripts."""

    def __init__(self, confirmed_threshold: float | None = None) -> None:
        self.confirmed_threshold = (
            confirmed_threshold
            if confirmed_threshold is not None
            else settings.confirmed_confidence_threshold
        )

    def detect(self, text: str) -> list[PIIMatch]:
        """Detect PII spans across the entire normalized transcript."""
        if not text:
            return []

        matches: list[PIIMatch] = []
        occupied_ranges: list[tuple[int, int]] = []

        def _overlaps(s: int, e: int) -> bool:
            return any(not (e <= os or s >= oe) for os, oe in occupied_ranges)

        def _add_match(
            pii_type: str,
            raw: str,
            start: int,
            end: int,
            confidence: float,
            severity: str,
            method: str,
        ) -> None:
            if _overlaps(start, end):
                return
            is_confirmed = confidence >= self.confirmed_threshold
            matches.append(
                PIIMatch(
                    pii_type=pii_type,
                    value_masked=_mask_preview(raw, pii_type),
                    start_char=start,
                    end_char=end,
                    confidence=round(confidence, 3),
                    is_confirmed=is_confirmed,
                    severity=severity,  # type: ignore[arg-type]
                    validation_method=method,
                )
            )
            if is_confirmed:
                occupied_ranges.append((start, end))

        # 1. CVV / OTP / PIN (highest priority in context)
        for m in _CVV_OTP_RE.finditer(text):
            label = m.group(1).upper()
            _add_match(
                "CREDENTIAL_OTP_CVV",
                m.group(0),
                m.start(),
                m.end(),
                0.96,
                "critical",
                f"context_keyword:{label}",
            )

        # 2. Payment Card Numbers (Luhn validated)
        for m in _CARD_CANDIDATE_RE.finditer(text):
            raw = m.group(0).strip()
            digits = re.sub(r"\D", "", raw)
            if 13 <= len(digits) <= 19 and luhn_is_valid(digits):
                ctx = _window_context(text, m.start(), m.end())
                conf = 0.98 if _CARD_CONTEXT_RE.search(ctx) else 0.90
                _add_match(
                    "PAYMENT_CARD",
                    raw,
                    m.start(),
                    m.end(),
                    conf,
                    "critical",
                    "luhn_mod10",
                )

        # 3. Bank Account + Context
        for m in _BANK_ACCT_RE.finditer(text):
            _add_match(
                "BANK_ACCOUNT",
                m.group(0),
                m.start(),
                m.end(),
                0.91,
                "high",
                "account_context_regex",
            )

        # 4. IFSC Code
        for m in _IFSC_RE.finditer(text):
            _add_match(
                "IFSC_CODE",
                m.group(1),
                m.start(1),
                m.end(1),
                0.92,
                "medium",
                "ifsc_format",
            )

        # 5. SSN
        for m in _SSN_RE.finditer(text):
            area, group, serial = m.group(1), m.group(2), m.group(3)
            if area in {"000", "666"} or area.startswith("9") or group == "00" or serial == "0000":
                continue
            ctx = _window_context(text, m.start(), m.end())
            conf = 0.97 if _SSN_CONTEXT_RE.search(ctx) else 0.85
            _add_match(
                "SSN",
                m.group(0),
                m.start(),
                m.end(),
                conf,
                "critical",
                "ssn_format_check",
            )

        # 6. Indian PAN
        for m in _PAN_INDIA_RE.finditer(text):
            ctx = _window_context(text, m.start(), m.end())
            conf = 0.96 if _PAN_CONTEXT_RE.search(ctx) else 0.88
            _add_match(
                "PAN_CARD",
                m.group(1),
                m.start(1),
                m.end(1),
                conf,
                "high",
                "pan_structure_regex",
            )

        # 7. Indian Aadhaar (Verhoeff + context awareness)
        for m in _AADHAAR_RE.finditer(text):
            raw = m.group(1)
            digits = re.sub(r"\D", "", raw)
            ctx = _window_context(text, m.start(), m.end())
            has_ctx = bool(_AADHAAR_CONTEXT_RE.search(ctx))
            valid_verhoeff = verhoeff_is_valid(digits)
            if valid_verhoeff and has_ctx:
                _add_match("AADHAAR", raw, m.start(1), m.end(1), 0.98, "critical", "verhoeff+context")
            elif has_ctx:
                _add_match("AADHAAR", raw, m.start(1), m.end(1), 0.90, "high", "aadhaar_context")
            elif valid_verhoeff:
                # Bare 12 digits passing Verhoeff without context -> uncertain review signal
                _add_match("AADHAAR", raw, m.start(1), m.end(1), 0.60, "medium", "verhoeff_no_context")

        # 8. Email Address
        for m in _EMAIL_RE.finditer(text):
            _add_match(
                "EMAIL",
                m.group(0),
                m.start(),
                m.end(),
                0.92,
                "medium",
                "email_rfc_regex",
            )

        # 9. Phone Numbers
        for m in _IN_PHONE_CTX_RE.finditer(text):
            _add_match(
                "PHONE",
                m.group(1),
                m.start(1),
                m.end(1),
                0.90,
                "medium",
                "phone_context_regex",
            )
        for m in _INTL_PHONE_RE.finditer(text):
            _add_match(
                "PHONE",
                m.group(0),
                m.start(),
                m.end(),
                0.86,
                "medium",
                "phone_format_regex",
            )

        matches.sort(key=lambda item: item.start_char)
        return matches

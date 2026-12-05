"""Deterministic PII masking engine ensuring Invariant 2 (no raw PII in exports)."""

from __future__ import annotations

from dataclasses import replace

from src.engine.pii_detector import PIIDetector
from src.engine.types import PIIMatch, ViolationFinding

_DEFAULT_DETECTOR = PIIDetector()


def _merge_match_spans(text_len: int, matches: list[PIIMatch]) -> list[tuple[int, int, str]]:
    """Sort and merge overlapping PII spans safely."""
    ordered = sorted(matches, key=lambda m: (m.start_char, m.end_char))
    merged: list[tuple[int, int, str]] = []
    for m in ordered:
        s = max(0, min(m.start_char, text_len))
        e = max(s, min(m.end_char, text_len))
        if not merged or s >= merged[-1][1]:
            merged.append((s, e, m.value_masked))
        else:
            prev_s, prev_e, prev_tag = merged[-1]
            merged[-1] = (prev_s, max(prev_e, e), prev_tag)
    return merged


def mask_text_with_span_map(
    text: str, matches: list[PIIMatch]
) -> tuple[str, list[tuple[int, int, int, int]]]:
    """Mask PII spans and return (masked_text, [(orig_s, orig_e, masked_s, masked_e), ...])."""
    if not text or not matches:
        return text, []

    merged = _merge_match_spans(len(text), matches)
    chunks: list[str] = []
    span_map: list[tuple[int, int, int, int]] = []
    cursor = 0
    masked_len = 0

    for orig_s, orig_e, replacement in merged:
        prefix = text[cursor:orig_s]
        chunks.append(prefix)
        masked_len += len(prefix)

        m_start = masked_len
        chunks.append(replacement)
        masked_len += len(replacement)
        m_end = masked_len

        span_map.append((orig_s, orig_e, m_start, m_end))
        cursor = orig_e

    tail = text[cursor:]
    chunks.append(tail)
    return "".join(chunks), span_map


def remap_offset_to_masked(
    orig_start: int,
    orig_end: int,
    span_map: list[tuple[int, int, int, int]],
) -> tuple[int, int]:
    """Map an original transcript character span [orig_start, orig_end) onto masked_text."""
    if not span_map:
        return orig_start, orig_end

    # If the finding falls inside or overlaps a masked PII span, highlight the redacted token(s)
    overlapping = [
        (m_s, m_e)
        for o_s, o_e, m_s, m_e in span_map
        if not (orig_end <= o_s or orig_start >= o_e)
    ]
    if overlapping:
        return overlapping[0][0], overlapping[-1][1]

    shift_start = 0
    shift_end = 0
    for o_s, o_e, m_s, m_e in span_map:
        delta = (m_e - m_s) - (o_e - o_s)
        if o_e <= orig_start:
            shift_start += delta
        if o_e <= orig_end:
            shift_end += delta
    return max(0, orig_start + shift_start), max(0, orig_end + shift_end)


def remap_findings_to_masked(
    findings: list[ViolationFinding],
    span_map: list[tuple[int, int, int, int]],
) -> list[ViolationFinding]:
    """Return findings with start_char/end_char aligned to masked_transcript."""
    if not span_map:
        return findings
    remapped: list[ViolationFinding] = []
    for f in findings:
        ms, me = remap_offset_to_masked(f.start_char, f.end_char, span_map)
        remapped.append(replace(f, start_char=ms, end_char=me))
    return remapped


def mask_text_with_matches(text: str, matches: list[PIIMatch]) -> str:
    """Mask all detected PII spans inside text while preserving non-overlapping structure."""
    masked, _ = mask_text_with_span_map(text, matches)
    return masked


def mask_sensitive_text(text: str, detector: PIIDetector | None = None) -> str:
    """Detect and mask all sensitive PII spans in arbitrary text."""
    if not text:
        return text
    active_detector = detector or _DEFAULT_DETECTOR
    matches = [m for m in active_detector.detect(text) if m.confidence >= 0.60]
    return mask_text_with_matches(text, matches)

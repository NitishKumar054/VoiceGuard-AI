"""Transcript normalization and canonical hashing module."""

from __future__ import annotations

import hashlib
import re
import unicodedata

from src.config import settings
from src.engine.types import NormalizedTranscript

# Strip zero-width and directional formatting characters used in adversarial obfuscation
_INVISIBLE_CHARS_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_INLINE_SPEAKER_RE = re.compile(
    r"(?<!\n)\s+((?:agent|assistant|bot|ai|customer|user|caller)\s*:)",
    re.IGNORECASE,
)
_TURN_LINE_RE = re.compile(r"^(agent|assistant|bot|ai|customer|user|caller)\s*:\s*(.*)$", re.IGNORECASE)


def _canonical_speaker(label: str) -> str:
    low = label.lower()
    if low in {"agent", "assistant", "bot", "ai"}:
        return "Agent"
    return "Customer"


def normalize_transcript(
    raw_text: str | None,
    *,
    max_chars: int | None = None,
) -> NormalizedTranscript:
    """Normalize raw transcript text for deterministic rule evaluation.

    - Applies Unicode NFKC normalization (folds full-width homoglyphs).
    - Removes invisible zero-width characters.
    - Splits inline speaker turns (e.g., "Customer: ... Agent: ...") onto separate lines.
    - Normalizes line endings and collapses excessive horizontal whitespace.
    - Parses speaker turns into canonical ('Agent' / 'Customer' / 'Unknown') pairs.
    """
    if raw_text is None:
        raw_text = ""
    if not isinstance(raw_text, str):
        raw_text = str(raw_text)

    original_len = len(raw_text)
    limit = max_chars if max_chars is not None else settings.max_transcript_chars

    text = unicodedata.normalize("NFKC", raw_text)
    text = _INVISIBLE_CHARS_RE.sub("", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Split inline speaker changes ("Customer: hi Agent: hello") so turn attribution works on CSV single-line cells
    text = _INLINE_SPEAKER_RE.sub(r"\n\1", text)

    lines: list[str] = []
    turns: list[tuple[str, str]] = []
    for raw_line in text.split("\n"):
        cleaned = _MULTI_SPACE_RE.sub(" ", raw_line).strip()
        if not cleaned:
            continue
        match = _TURN_LINE_RE.match(cleaned)
        if match:
            speaker = _canonical_speaker(match.group(1))
            utterance = match.group(2).strip()
            lines.append(f"{speaker}: {utterance}")
            turns.append((speaker, utterance))
        else:
            lines.append(cleaned)
            turns.append(("Unknown", cleaned))

    normalized = _MULTI_NEWLINE_RE.sub("\n\n", "\n".join(lines)).strip()
    was_truncated = False
    if len(normalized) > limit:
        normalized = normalized[:limit]
        was_truncated = True

    is_empty = len(normalized) == 0
    transcript_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    return NormalizedTranscript(
        original_length=original_len,
        normalized_text=normalized,
        turns=turns,
        was_truncated=was_truncated,
        is_empty=is_empty,
        transcript_hash=transcript_hash,
    )

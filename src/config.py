"""Application configuration for VoiceGuard AI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings loaded from environment variables."""

    app_name: str = "VoiceGuard AI"
    app_version: str = "1.0.0"
    db_path: Path = Path(
        os.getenv("VOICEGUARD_DB_PATH", str(BASE_DIR / "data" / "voiceguard.db"))
    )
    sample_data_path: Path = Path(
        os.getenv("VOICEGUARD_SAMPLE_DATA", str(BASE_DIR / "data" / "sample_calls.json"))
    )
    sla_latency_ms: float = float(os.getenv("VOICEGUARD_SLA_MS", "200.0"))
    medium_risk_threshold: float = float(os.getenv("VOICEGUARD_MEDIUM_THRESHOLD", "0.35"))
    high_risk_threshold: float = float(os.getenv("VOICEGUARD_HIGH_THRESHOLD", "0.70"))
    critical_risk_threshold: float = float(os.getenv("VOICEGUARD_CRITICAL_THRESHOLD", "0.85"))
    confirmed_confidence_threshold: float = float(
        os.getenv("VOICEGUARD_CONFIRMED_CONFIDENCE", "0.70")
    )
    max_transcript_chars: int = int(os.getenv("VOICEGUARD_MAX_TRANSCRIPT_CHARS", "250000"))
    batch_workers: int = int(os.getenv("VOICEGUARD_BATCH_WORKERS", "4"))
    seed_on_startup: bool = os.getenv("VOICEGUARD_SEED_ON_STARTUP", "true").lower() in {
        "1",
        "true",
        "yes",
    }

    @property
    def database_url(self) -> str:
        """Return SQLAlchemy SQLite connection URI."""
        return f"sqlite:///{self.db_path.as_posix()}"


settings = Settings()

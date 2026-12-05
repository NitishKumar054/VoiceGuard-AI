"""Pydantic API request and response schemas for VoiceGuard AI."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    """Single transcript analysis payload."""

    call_id: str = Field(..., min_length=1, max_length=128)
    transcript: str = Field(..., max_length=200_000)
    agent_id: str = Field(default="voice-agent-01", max_length=128)
    channel: str = Field(default="inbound_voice", max_length=64)
    data_source: Literal["production", "uploaded", "synthetic"] = "production"
    duration_seconds: float = Field(default=0.0, ge=0.0)
    call_timestamp: datetime | None = None


class ViolationFindingOut(BaseModel):
    category: str
    severity: str
    confidence: float
    is_confirmed: bool
    evidence_masked: str
    start_char: int
    end_char: int
    policy_code: str
    policy_name: str
    recommended_action: str
    reason: str = ""


class PIIMatchOut(BaseModel):
    pii_type: str
    value_masked: str
    start_char: int
    end_char: int
    confidence: float
    is_confirmed: bool
    severity: str
    validation_method: str


class AnalyzeResponse(BaseModel):
    call_id: str
    agent_id: str
    channel: str
    data_source: str
    policy_version: str
    risk_score: float
    severity: str
    status: str
    masked_transcript: str
    confirmed_violations: list[ViolationFindingOut]
    uncertain_signals: list[ViolationFindingOut]
    pii_matches: list[PIIMatchOut]
    recommended_action: str
    alert_required: bool
    processing_time_ms: float
    idempotent_hit: bool


class PolicyUpdateRequest(BaseModel):
    enabled: bool | None = None
    weight: float | None = Field(default=None, ge=0.0, le=1.0)
    severity: Literal["low", "medium", "high", "critical"] | None = None
    description: str | None = None


class PolicyCreateRequest(BaseModel):
    policy_code: str = Field(..., min_length=3, max_length=64)
    name: str = Field(..., min_length=3, max_length=128)
    category: str = Field(..., min_length=2, max_length=64)
    description: str = Field(..., min_length=5)
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    weight: float = Field(default=0.6, ge=0.0, le=1.0)
    keywords: list[str] = Field(default_factory=list)
    recommended_action: str = Field(..., min_length=3)


class SyntheticSimulationRequest(BaseModel):
    count: int = Field(default=1000, ge=1, le=100_000)
    seed: int = Field(default=42)
    persist_to_db: bool = Field(
        default=True,
        description="When true, persists up to persist_limit records or full dataset into SQLite.",
    )


class SettingsUpdateRequest(BaseModel):
    sla_latency_ms: float | None = Field(default=None, ge=10.0, le=10_000.0)
    medium_risk_threshold: float | None = Field(default=None, ge=0.05, le=0.90)
    high_risk_threshold: float | None = Field(default=None, ge=0.10, le=0.98)
    confirmed_confidence_threshold: float | None = Field(default=None, ge=0.50, le=0.99)
    mask_exports: bool | None = None
    alert_on_high_severity: bool | None = None

"""SQLAlchemy ORM models for VoiceGuard AI."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.session import Base


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class CallRecord(Base):
    """Analyzed voice-agent call transcript and summary risk metrics."""

    __tablename__ = "call_records"
    __table_args__ = (
        CheckConstraint("risk_score >= 0.0 AND risk_score <= 1.0", name="ck_call_risk_bounds"),
        Index("ix_call_records_call_id", "call_id"),
        Index("ix_call_records_data_source", "data_source"),
        Index("ix_call_records_status", "status"),
        Index("ix_call_records_timestamp", "call_timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    call_id: Mapped[str] = mapped_column(String(128), nullable=False)
    agent_id: Mapped[str] = mapped_column(String(128), nullable=False, default="voice-agent-01")
    channel: Mapped[str] = mapped_column(String(64), nullable=False, default="inbound_voice")
    data_source: Mapped[str] = mapped_column(String(32), nullable=False, default="production")
    transcript_masked: Mapped[str] = mapped_column(Text, nullable=False)
    transcript_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    call_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    processing_time_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="low")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="compliant")
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False)
    batch_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    violations: Mapped[list["ViolationRecord"]] = relationship(
        back_populates="call_record", cascade="all, delete-orphan"
    )
    audit_record: Mapped["AuditRecord | None"] = relationship(
        back_populates="call_record", cascade="all, delete-orphan", uselist=False
    )


class ViolationRecord(Base):
    """Individual detected violation or uncertain signal tied to a call."""

    __tablename__ = "violation_records"
    __table_args__ = (
        CheckConstraint("confidence >= 0.0 AND confidence <= 1.0", name="ck_violation_confidence"),
        Index("ix_violation_call_id", "call_id"),
        Index("ix_violation_category", "category"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    call_record_id: Mapped[int] = mapped_column(ForeignKey("call_records.id", ondelete="CASCADE"), nullable=False)
    call_id: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    evidence_masked: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_start: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    evidence_end: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    policy_code: Mapped[str] = mapped_column(String(64), nullable=False)
    policy_name: Mapped[str] = mapped_column(String(128), nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    call_record: Mapped["CallRecord"] = relationship(back_populates="violations")


class AuditRecord(Base):
    """Immutable idempotent audit trail for every completed analysis."""

    __tablename__ = "audit_records"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_audit_idempotency_key"),
        CheckConstraint("risk_score >= 0.0 AND risk_score <= 1.0", name="ck_audit_risk_bounds"),
        Index("ix_audit_call_id", "call_id"),
        Index("ix_audit_severity", "severity"),
        Index("ix_audit_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    call_record_id: Mapped[int] = mapped_column(ForeignKey("call_records.id", ondelete="CASCADE"), nullable=False)
    call_id: Mapped[str] = mapped_column(String(128), nullable=False)
    detected_issues_json: Mapped[str] = mapped_column(Text, nullable=False)
    primary_issue: Mapped[str] = mapped_column(String(128), nullable=False, default="None")
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    supporting_evidence: Mapped[str] = mapped_column(Text, nullable=False)
    action_taken: Mapped[str] = mapped_column(String(128), nullable=False)
    data_source: Mapped[str] = mapped_column(String(32), nullable=False, default="production")
    policy_version: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    call_record: Mapped["CallRecord"] = relationship(back_populates="audit_record")
    alert: Mapped["AlertRecord | None"] = relationship(
        back_populates="audit_record", cascade="all, delete-orphan", uselist=False
    )


class AlertRecord(Base):
    """Alerts generated for high-severity and critical violations."""

    __tablename__ = "alert_records"
    __table_args__ = (
        UniqueConstraint("audit_record_id", name="uq_alert_audit_record"),
        Index("ix_alert_severity", "severity"),
        Index("ix_alert_acknowledged", "acknowledged"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audit_record_id: Mapped[int] = mapped_column(ForeignKey("audit_records.id", ondelete="CASCADE"), nullable=False)
    call_id: Mapped[str] = mapped_column(String(128), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    audit_record: Mapped["AuditRecord"] = relationship(back_populates="alert")


class PolicyRule(Base):
    """Safety policy definition with mandatory lock enforcement."""

    __tablename__ = "policy_rules"
    __table_args__ = (UniqueConstraint("policy_code", name="uq_policy_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    policy_code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    keywords_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class BatchJob(Base):
    """Batch upload or synthetic simulation run metadata."""

    __tablename__ = "batch_jobs"
    __table_args__ = (UniqueConstraint("batch_id", name="uq_batch_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    batch_id: Mapped[str] = mapped_column(String(64), nullable=False)
    filename: Mapped[str] = mapped_column(String(256), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    data_source: Mapped[str] = mapped_column(String(32), nullable=False, default="uploaded")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="processing")
    total_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    succeeded_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    flagged_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    duration_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    failures: Mapped[list["BatchFailure"]] = relationship(
        back_populates="batch_job", cascade="all, delete-orphan"
    )


class BatchFailure(Base):
    """Explicit failure record for invalid rows in a batch."""

    __tablename__ = "batch_failures"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    batch_job_id: Mapped[int] = mapped_column(ForeignKey("batch_jobs.id", ondelete="CASCADE"), nullable=False)
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    call_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_type: Mapped[str] = mapped_column(String(64), nullable=False)
    error_message: Mapped[str] = mapped_column(Text, nullable=False)
    raw_preview_masked: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    batch_job: Mapped["BatchJob"] = relationship(back_populates="failures")


class InvariantCheckRun(Base):
    """Persisted results of invariant verification executions."""

    __tablename__ = "invariant_check_runs"
    __table_args__ = (Index("ix_invariant_run_id", "run_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(64), nullable=False)
    invariant_id: Mapped[str] = mapped_column(String(32), nullable=False)
    invariant_name: Mapped[str] = mapped_column(String(128), nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class SystemSetting(Base):
    """Runtime configurable application settings."""

    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

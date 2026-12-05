"""Single-call analysis pipeline connecting DB policy state with SafetyAuditor."""

from __future__ import annotations

from datetime import datetime
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.config import settings
from src.database.models import CallRecord, PolicyRule, SystemSetting
from src.database.repository import get_policy_version, persist_analysis_result
from src.engine.auditor import SafetyAuditor
from src.engine.policy_engine import policy_specs_from_orm
from src.engine.types import AnalysisResult, DataSource


def load_runtime_thresholds(db: Session) -> dict[str, float]:
    """Read configurable thresholds from SystemSetting with safe defaults."""
    med = db.get(SystemSetting, "medium_risk_threshold")
    high = db.get(SystemSetting, "high_risk_threshold")
    conf = db.get(SystemSetting, "confirmed_confidence_threshold")
    return {
        "medium": float(med.value) if med else settings.medium_risk_threshold,
        "high": float(high.value) if high else settings.high_risk_threshold,
        "confirmed": float(conf.value) if conf else settings.confirmed_confidence_threshold,
    }


def analyze_and_persist(
    db: Session,
    *,
    call_id: str,
    transcript: str,
    agent_id: str = "voice-agent-01",
    channel: str = "inbound_voice",
    data_source: DataSource = "production",
    call_timestamp: datetime | None = None,
    duration_seconds: float = 0.0,
    batch_id: str | None = None,
) -> tuple[AnalysisResult, CallRecord, bool]:
    """Run full safety analysis using current DB policies and persist idempotently."""
    thresholds = load_runtime_thresholds(db)
    orm_rules = db.scalars(select(PolicyRule)).all()
    specs = policy_specs_from_orm(orm_rules) if orm_rules else None
    policy_version = get_policy_version(db)

    auditor = SafetyAuditor(confirmed_threshold=thresholds["confirmed"])
    result = auditor.analyze(
        transcript,
        call_id=call_id,
        agent_id=agent_id,
        channel=channel,
        data_source=data_source,
        call_timestamp=call_timestamp,
        duration_seconds=duration_seconds,
        policy_version=policy_version,
        policies=specs,
        batch_id=batch_id,
        medium_threshold=thresholds["medium"],
        high_threshold=thresholds["high"],
    )
    call_rec, _, created = persist_analysis_result(db, result)
    return result, call_rec, created

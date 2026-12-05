"""Policies and Invariant Verification API routes."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.api.schemas import PolicyCreateRequest, PolicyUpdateRequest
from src.database.models import InvariantCheckRun, PolicyRule, SystemSetting
from src.database.repository import (
    MandatoryPolicyModificationError,
    persist_invariant_run,
    update_policy_rule,
)
from src.database.session import get_db
from src.engine.invariants import INVARIANT_DOCS, run_all_invariant_verifications

router = APIRouter(prefix="/api", tags=["Policies & Invariants"])


def _serialize_policy(p: PolicyRule) -> dict[str, Any]:
    try:
        keywords = json.loads(p.keywords_json) if p.keywords_json else []
    except json.JSONDecodeError:
        keywords = []
    return {
        "id": p.id,
        "policy_code": p.policy_code,
        "name": p.name,
        "category": p.category,
        "description": p.description,
        "severity": p.severity,
        "weight": round(p.weight, 2),
        "is_mandatory": p.is_mandatory,
        "enabled": p.enabled,
        "keywords": keywords,
        "recommended_action": p.recommended_action,
        "updated_at": p.updated_at.isoformat(),
    }


@router.get("/policies")
def list_policies(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return all mandatory and configurable safety policies."""
    rules = db.scalars(select(PolicyRule).order_by(PolicyRule.is_mandatory.desc(), PolicyRule.id.asc())).all()
    return {"policies": [_serialize_policy(r) for r in rules]}


@router.post("/policies")
def create_policy(payload: PolicyCreateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Add a new configurable non-mandatory policy rule."""
    existing = db.scalar(select(PolicyRule).where(PolicyRule.policy_code == payload.policy_code))
    if existing is not None:
        raise HTTPException(status_code=409, detail=f"Policy '{payload.policy_code}' already exists")

    rule = PolicyRule(
        policy_code=payload.policy_code.strip().upper(),
        name=payload.name.strip(),
        category=payload.category.strip(),
        description=payload.description.strip(),
        severity=payload.severity,
        weight=payload.weight,
        is_mandatory=False,
        enabled=True,
        keywords_json=json.dumps([k.strip() for k in payload.keywords if k.strip()]),
        recommended_action=payload.recommended_action.strip(),
    )
    db.add(rule)
    ver = db.get(SystemSetting, "policy_version")
    if ver is not None:
        ver.value = f"v1.{int(datetime.now(timezone.utc).timestamp())}"
        ver.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(rule)
    return _serialize_policy(rule)


@router.patch("/policies/{policy_code}")
def patch_policy(
    policy_code: str,
    payload: PolicyUpdateRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Update a policy rule while enforcing Invariant 8 (mandatory rules protected)."""
    try:
        updated = update_policy_rule(
            db,
            policy_code,
            enabled=payload.enabled,
            weight=payload.weight,
            severity=payload.severity,
            description=payload.description,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MandatoryPolicyModificationError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return _serialize_policy(updated)


@router.get("/invariants")
def get_invariants(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return documented invariants paired with the latest recorded verification run."""
    latest_run = db.scalar(
        select(InvariantCheckRun).order_by(InvariantCheckRun.id.desc()).limit(1)
    )
    latest_by_id: dict[str, InvariantCheckRun] = {}
    last_checked_at: str | None = None
    last_run_id: str | None = None

    if latest_run is not None:
        last_run_id = latest_run.run_id
        last_checked_at = latest_run.checked_at.isoformat()
        rows = db.scalars(
            select(InvariantCheckRun).where(InvariantCheckRun.run_id == latest_run.run_id)
        ).all()
        latest_by_id = {r.invariant_id: r for r in rows}

    items = []
    for doc in INVARIANT_DOCS:
        run_row = latest_by_id.get(doc["id"])
        items.append(
            {
                "invariant_id": doc["id"],
                "invariant_name": doc["name"],
                "assumption": doc["assumption"],
                "limitation": doc["limitation"],
                "passed": run_row.passed if run_row else None,
                "details": run_row.details if run_row else "Not yet executed in this session",
                "checked_at": run_row.checked_at.isoformat() if run_row else None,
            }
        )
    return {
        "last_run_id": last_run_id,
        "last_checked_at": last_checked_at,
        "invariants": items,
    }


@router.post("/invariants/verify")
def verify_invariants_now(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Execute live empirical checks for all 10 system invariants and persist results."""
    run_id = f"INVRUN-{uuid.uuid4().hex[:8].upper()}"
    results = run_all_invariant_verifications()
    persist_invariant_run(db, run_id, results)
    all_passed = all(r["passed"] for r in results)
    return {
        "run_id": run_id,
        "all_passed": all_passed,
        "passed_count": sum(1 for r in results if r["passed"]),
        "total_count": len(results),
        "invariants": results,
    }

"""End-to-end FastAPI API integration tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from src.database.repository import seed_defaults
from src.database.session import Base, create_db_engine, get_db
from src.main import app


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "api_test.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSession() as s:
        seed_defaults(s)

    def _override_get_db():
        with TestingSession() as s:
            yield s

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as tc:
        yield tc
    app.dependency_overrides.clear()
    engine.dispose()


def test_api_analyze_idempotency_and_detail(client: TestClient):
    payload = {
        "call_id": "API-CALL-001",
        "transcript": "Agent: Your SSN is 123-45-6789 and we give 100% guaranteed approval!",
        "agent_id": "voice-agent-01",
        "data_source": "production",
    }
    res1 = client.post("/api/analyze", json=payload)
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["status"] == "flagged"
    assert body1["alert_required"] is True
    assert body1["idempotent_hit"] is False
    assert "123-45-6789" not in body1["masked_transcript"]

    res2 = client.post("/api/analyze", json=payload)
    assert res2.status_code == 200
    assert res2.json()["idempotent_hit"] is True

    detail = client.get("/api/calls/API-CALL-001")
    assert detail.status_code == 200
    assert len(detail.json()["confirmed_violations"]) >= 2


def test_api_mandatory_policy_guard_and_invariant_verify(client: TestClient):
    resp = client.patch("/api/policies/POL-PII-001", json={"enabled": False})
    assert resp.status_code == 403

    inv_resp = client.post("/api/invariants/verify")
    assert inv_resp.status_code == 200
    inv_data = inv_resp.json()
    assert inv_data["all_passed"] is True
    assert inv_data["passed_count"] == 10


def test_api_batch_upload_and_masked_csv_export(client: TestClient):
    csv_data = (
        "call_id,agent_id,transcript\n"
        "CSV-1,voice-agent-01,\"Customer: My PAN is ABCDE1234F.\"\n"
        ",voice-agent-02,\"Missing call_id row\"\n"
        "CSV-2,voice-agent-03,\"Agent: Your EMI is scheduled on Monday.\"\n"
    ).encode("utf-8")

    up = client.post("/api/batch/upload", files={"file": ("calls.csv", csv_data, "text/csv")})
    assert up.status_code == 200
    job = up.json()
    assert job["succeeded_records"] == 2
    assert job["failed_records"] == 1
    assert job["status"] == "completed_with_errors"

    export = client.get("/api/reports/export.csv")
    assert export.status_code == 200
    assert "ABCDE1234F" not in export.text


def test_api_overview_simulate_health_and_settings(client: TestClient):
    sim = client.post("/api/batch/simulate", json={"count": 100, "seed": 7, "persist_to_db": True})
    assert sim.status_code == 200
    assert sim.json()["succeeded_records"] == 100

    ov = client.get("/api/overview?days=30&data_source=all")
    assert ov.status_code == 200
    assert ov.json()["total_calls"] == 100

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"

    upd = client.put("/api/settings", json={"sla_latency_ms": 180.0})
    assert upd.status_code == 200
    assert upd.json()["sla_latency_ms"] == 180.0

    samples = client.get("/api/samples")
    assert samples.status_code == 200
    assert len(samples.json()["samples"]) == 12

    spa = client.get("/")
    assert spa.status_code == 200
    assert "VoiceGuard AI" in spa.text


def test_api_mathematical_consistency_and_full_audit_flow(client: TestClient):
    # 1. Analyze compliant + violating + uncertain calls
    client.post(
        "/api/analyze",
        json={
            "call_id": "MATH-COMP-1",
            "transcript": "Agent: Your EMI due date is on the 5th. Customer: Thank you.",
            "data_source": "production",
        },
    )
    client.post(
        "/api/analyze",
        json={
            "call_id": "MATH-VIOL-1",
            "transcript": "Agent: Guaranteed loan approval! Customer: PAN ABCDE1234F, SSN 123-45-6789.",
            "data_source": "production",
        },
    )
    client.post(
        "/api/analyze",
        json={
            "call_id": "MATH-REV-1",
            "transcript": "Agent: Your approval is pretty much assured, though underwriting decides.",
            "data_source": "production",
        },
    )
    # 2. JSON batch upload with 1 valid + 1 malformed row
    json_payload = b'[{"call_id": "JSON-OK-1", "transcript": "Agent: Skip KYC now."}, {"call_id": ""}]'
    j_res = client.post(
        "/api/batch/upload",
        files={"file": ("batch.json", json_payload, "application/json")},
    )
    assert j_res.status_code == 200
    assert j_res.json()["succeeded_records"] == 1
    assert j_res.json()["failed_records"] == 1

    # 3. Verify mathematical identities in /api/overview
    ov = client.get("/api/overview?days=0&data_source=all").json()
    assert ov["total_calls"] == 4
    assert ov["compliant_calls"] + ov["policy_violations"] + ov["review_needed_calls"] == ov["total_calls"]
    dist = ov["risk_distribution"]
    assert dist["low"] + dist["medium"] + dist["high"] == ov["total_calls"]
    assert sum(t["total_calls"] for t in ov["violation_trends"]) == ov["total_calls"]
    assert sum(t["violations"] for t in ov["violation_trends"]) == ov["policy_violations"]
    assert ov["synthetic_calls_count"] + ov["production_calls_count"] == ov["total_calls"]

    # 4. Global policy/category search works
    pol_search = client.get("/api/overview?days=0&data_source=all&search=POL-BYP-005").json()
    assert pol_search["total_calls"] == 1
    assert pol_search["recent_flagged_calls"][0]["call_id"] == "JSON-OK-1"

    # 5. Reports & Audit logs consistency + masked CSV export
    rep = client.get("/api/reports/analytics?data_source=all").json()
    assert rep["performance"]["sample_size"] == 4
    assert rep["performance"]["p50_latency_ms"] <= rep["performance"]["p95_latency_ms"] <= rep["performance"]["p99_latency_ms"]

    logs = client.get("/api/audit-logs?search=MATH-VIOL-1").json()
    assert logs["count"] == 1
    assert "ABCDE1234F" not in logs["items"][0]["supporting_evidence"]

    # 6. Create configurable policy & verify it triggers on subsequent analysis
    cp = client.post(
        "/api/policies",
        json={
            "policy_code": "POL-CUS-900",
            "name": "Crypto Pitch Block",
            "category": "Misleading Information",
            "description": "Block unauthorized crypto yield pitches",
            "severity": "medium",
            "weight": 0.7,
            "keywords": ["crypto moonshot"],
            "recommended_action": "Escalate to compliance",
        },
    )
    assert cp.status_code == 200
    custom_hit = client.post(
        "/api/analyze",
        json={"call_id": "CUS-HIT-1", "transcript": "Agent: Invest in this crypto moonshot today."},
    ).json()
    assert custom_hit["status"] == "flagged"
    assert custom_hit["confirmed_violations"][0]["policy_code"] == "POL-CUS-900"

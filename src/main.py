"""FastAPI application entry point for VoiceGuard AI."""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from src.api.routes_analysis import router as analysis_router
from src.api.routes_batch import router as batch_router
from src.api.routes_policies import router as policies_router
from src.api.routes_reports import router as reports_router
from src.api.routes_system import router as system_router
from src.config import BASE_DIR, settings
from src.database.models import CallRecord
from src.database.repository import seed_defaults
from src.database.session import SessionLocal, init_db
from src.engine.auditor import SafetyAuditor
from src.processing.batch_processor import process_json_records

logger = logging.getLogger("voiceguard")

FRONTEND_DIST = BASE_DIR / "src" / "frontend" / "dist"


def _bootstrap_sample_data() -> None:
    """Seed policies, settings, and initial sample calls if database is empty."""
    init_db()
    with SessionLocal() as db:
        seed_defaults(db)
        if not settings.seed_on_startup:
            return
        existing_calls = db.scalar(select(func.count(CallRecord.id))) or 0
        if existing_calls > 0:
            return
        sample_path = Path(settings.sample_data_path)
        if sample_path.exists():
            try:
                payload = json.loads(sample_path.read_text(encoding="utf-8"))
                records = payload.get("calls", payload) if isinstance(payload, dict) else payload
                if isinstance(records, list) and records:
                    process_json_records(
                        db,
                        SafetyAuditor(),
                        records,
                        filename=sample_path.name,
                        source_type="json",
                        data_source="synthetic",
                    )
                    logger.info("Seeded %d sample evaluation calls.", len(records))
            except Exception as exc:
                logger.warning("Failed to seed initial sample data: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _bootstrap_sample_data()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="AI-Powered Voice Agent Safety, Compliance & Invariant Verification Framework",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analysis_router)
app.include_router(batch_router)
app.include_router(policies_router)
app.include_router(reports_router)
app.include_router(system_router)


if FRONTEND_DIST.exists() and (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    """Serve built React SPA for non-API routes when dist exists."""
    if full_path.startswith("api/"):
        return {"detail": "Not Found"}
    index_file = FRONTEND_DIST / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {
        "service": settings.app_name,
        "status": "running",
        "docs": "/docs",
        "note": "Frontend build not found at src/frontend/dist; run `npm run build` in src/frontend.",
    }

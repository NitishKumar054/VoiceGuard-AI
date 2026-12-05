"""Shared pytest fixtures providing isolated SQLite WAL databases."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from src.database.repository import seed_defaults
from src.database.session import Base, create_db_engine
from src.engine.auditor import SafetyAuditor


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    """Provide an isolated SQLite WAL database session seeded with defaults."""
    db_file = tmp_path / "test_voiceguard.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSession() as session:
        seed_defaults(session)
        yield session

    engine.dispose()


@pytest.fixture()
def db_factory(tmp_path: Path):
    """Provide a session factory pointing to a shared temp SQLite WAL database for concurrency tests."""
    db_file = tmp_path / "concurrent_voiceguard.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with TestingSession() as s:
        seed_defaults(s)
    yield TestingSession
    engine.dispose()


@pytest.fixture()
def auditor() -> SafetyAuditor:
    """Return a clean SafetyAuditor instance."""
    return SafetyAuditor()

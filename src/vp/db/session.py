"""Engine/session factory.

Runtime store is Postgres via `VP_DATABASE_URL`
(default postgresql+psycopg2://… on 127.0.0.1:5432). Tests and offline runs
pass a sqlite URL; both dialects share the same migrations.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

DEFAULT_SQLITE = "sqlite:///vp_dev.db"


def database_url() -> str:
    return os.environ.get("VP_DATABASE_URL", DEFAULT_SQLITE)


def make_engine(url: str | None = None) -> Engine:
    url = url or database_url()
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False, "timeout": 60})
    return create_engine(url, pool_pre_ping=True)


@contextmanager
def session_scope(engine: Engine) -> Iterator[Session]:
    """Transactional scope: commit on success, roll back on error."""
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

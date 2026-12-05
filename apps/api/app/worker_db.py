"""Synchronous DB session for the RQ worker process. FastAPI request handlers use the async
engine in app/db.py; the worker uses this one because RQ job functions run synchronously."""

from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


@lru_cache
def get_sync_engine():
    settings = get_settings()
    sync_url = settings.database_url.replace("postgresql+asyncpg://", "postgresql+psycopg://")
    return create_engine(sync_url, pool_pre_ping=True)


def get_worker_session() -> Session:
    SessionLocal = sessionmaker(bind=get_sync_engine(), expire_on_commit=False)
    return SessionLocal()
